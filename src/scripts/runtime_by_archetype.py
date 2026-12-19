"""
Simulation time by archetype for a model set that has been run as a batch.

Reads the model set's manifest (archetype, floors, zones per building) and the
batch record that simulated it (start, end and duration of every EnergyPlus
run) and reports, per archetype: buildings, zones per model and simulation
seconds per model (median, maximum, sum); and for the batch: workers, wall-
clock time, summed simulation time and buildings per hour. It shows how
throughput depends on the mix of building types, which a benchmark on houses
alone does not.

Usage:
    python scripts/runtime_by_archetype.py --workspace outputs/case_study --stock-id case_study \
        --model-set-id baseline [--out runtime.json]
"""

import argparse
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path


def find_batch(workspace: Path, model_dir: Path, ids):
    """The most recent batch whose models are this model set's buildings."""
    best = None
    for path in sorted((workspace / "batches").glob("*/manifest.json")):
        batch = json.loads(path.read_text(encoding="utf-8"))
        models = batch.get("models") or []
        if not models or {m["label"] for m in models} - ids:
            continue
        if model_dir.name not in Path(models[0]["input_idf_path"]).parts:
            continue
        if best is None or batch["created_at"] > best["created_at"]:
            best = batch
    return best


def main(argv=None):
    ap = argparse.ArgumentParser(description="Simulation time by archetype for a simulated model set")
    ap.add_argument("--workspace", type=Path, required=True)
    ap.add_argument("--stock-id", required=True)
    ap.add_argument("--model-set-id", required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)

    model_dir = a.workspace / "stocks" / a.stock_id / "models" / a.model_set_id
    manifest = json.loads((model_dir / "manifest.json").read_text(encoding="utf-8"))
    info = {m["building_id"]: m for m in manifest["models"]}
    batch = find_batch(a.workspace, model_dir, set(info))
    if batch is None:
        raise SystemExit(f"No batch record for {model_dir} under {a.workspace / 'batches'}")
    runs = [m for m in batch["models"] if m.get("status") == "success" and m.get("duration_seconds")]
    by = {}
    for m in runs:
        by.setdefault(info[m["label"]]["archetype"], []).append(m)
    rows = {}
    for archetype, ms in sorted(by.items(), key=lambda kv: -sum(m["duration_seconds"] for m in kv[1])):
        secs = [m["duration_seconds"] for m in ms]
        zones = [info[m["label"]].get("zones") or 0 for m in ms]
        area = [info[m["label"]].get("gross_floor_area_m2") or 0 for m in ms]
        rows[archetype] = {"buildings": len(ms), "median_zones": statistics.median(zones),
                           "median_floor_area_m2": round(statistics.median(area)),
                           "median_s": round(statistics.median(secs), 1), "max_s": round(max(secs), 1),
                           "sum_s": round(sum(secs))}
    start = min(datetime.fromisoformat(m["started_at"]) for m in runs)
    end = max(datetime.fromisoformat(m["completed_at"]) for m in runs)
    wall = (end - start).total_seconds()
    total = sum(m["duration_seconds"] for m in runs)
    out = {
        "stock_id": a.stock_id, "model_set_id": a.model_set_id, "batch_id": batch["batch_id"],
        "energyplus": manifest.get("energyplus_idd_version"), "workers": batch["max_workers"],
        "buildings": len(runs), "failed": len(batch["models"]) - len(runs),
        "wall_clock_s": round(wall), "summed_simulation_s": round(total),
        "speedup_over_serial": round(total / wall, 2), "buildings_per_hour": round(3600 * len(runs) / wall),
        "median_s_per_building": round(statistics.median(m["duration_seconds"] for m in runs), 1),
        "by_archetype": rows,
    }
    text = json.dumps(out, indent=1)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
