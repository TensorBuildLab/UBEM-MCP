"""
How much do the neighbor-shading settings change a district's results?

Starting from a model set that has been simulated with the default shading
settings (60 m search radius, at most 20 neighboring buildings and 60 shading
surfaces per building), this script regenerates the same buildings with other
settings, simulates only the models that actually changed, and compares
annual energy, cooling, heating and the electric peak with the reference.

Default variants:
    none      no neighbor shading at all
    uncapped  the default radius, with no limit on neighbors or surfaces
    wide      a 150 m radius, with no limit on neighbors or surfaces

Usage (inside the dev container, from src/):
    uv run python scripts/run_shading_sensitivity.py --workspace outputs/case_study \
        --stock-id case_study --reference baseline --out outputs/shading/campus.json [--workers 4] \
        [--variants '{"none": {"enabled": false}}'] [--sample 16 --only-limited]

--sample N simulates N of the reference buildings (evenly spaced when sorted
by floor area); with --only-limited they are drawn from the buildings whose
shading the default limits cut short. A variant whose result file exists is
not run again.
"""

import argparse
import asyncio
import csv
import json
import shutil
import statistics
import sys
import time
from pathlib import Path

from ubem_mcp_server.batch_manager import BatchManager
from ubem_mcp_server.config import Config
from ubem_mcp_server.urban.stock_manager import StockManager, scan_runs

VARIANTS = {
    "none": {"enabled": False},
    "uncapped": {"max_neighbors": None, "max_surfaces": None},
    "wide": {"radius_m": 150.0, "max_neighbors": None, "max_surfaces": None},
}
COLUMNS = ("total_kwh", "electricity_kwh", "natural_gas_kwh", "cooling_kwh", "heating_kwh", "fans_kwh")


async def _simulate(bm: BatchManager, models, weather_file: str, workers: int, run_dir: Path):
    """Run the models as one batch and wait for it (the batch needs a running event loop)."""
    sub = bm.submit_batch(models, weather_file=weather_file, max_workers=workers, output_directory=str(run_dir))
    while not bm.get_status(sub["batch_id"])["is_complete"]:
        await asyncio.sleep(5)
    return bm.get_results(sub["batch_id"])


def _table(path: Path):
    with open(path, newline="", encoding="utf-8") as f:
        return {r["building_id"]: r for r in csv.DictReader(f)}


def _num(row, col):
    try:
        return float(row.get(col) or 0.0)
    except ValueError:
        return 0.0


def _pct(new, old):
    return round(100.0 * (new / old - 1.0), 3) if old else None


def _spread(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {"n": len(values), "median": round(statistics.median(values), 2),
            "min": round(min(values), 2), "max": round(max(values), 2)}


def compare(reference: dict, variant: dict, ids, changed) -> dict:
    """Sums over `ids` and per-building changes over `changed`, variant against reference."""
    out = {}
    for col in COLUMNS:
        ref = sum(_num(reference[b], col) for b in ids)
        var = sum(_num(variant[b], col) for b in ids)
        out[col] = {"reference": round(ref, 1), "variant": round(var, 1), "change_pct": _pct(var, ref)}
    out["per_changed_building_change_pct"] = {
        col: _spread([_pct(_num(variant[b], col), _num(reference[b], col)) for b in changed])
        for col in ("total_kwh", "cooling_kwh", "heating_kwh")}
    return out


def pick(models, sample, only_limited):
    pool = [m for m in models if not only_limited
            or any("shading limited" in n for n in m.get("notes") or [])]
    pool.sort(key=lambda m: m["gross_floor_area_m2"])
    if not sample or sample >= len(pool):
        return [m["building_id"] for m in pool]
    step = len(pool) / sample
    return [pool[int(i * step + step / 2)]["building_id"] for i in range(sample)]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sensitivity of district results to the neighbor-shading settings")
    ap.add_argument("--workspace", type=Path, required=True, help="output folder that holds stocks/ and batches/")
    ap.add_argument("--stock-id", required=True)
    ap.add_argument("--reference", required=True, help="simulated model set with the default shading settings")
    ap.add_argument("--variants", help="JSON object {name: shading settings}; default: none, uncapped, wide")
    ap.add_argument("--sample", type=int, help="number of buildings to simulate (default: all)")
    ap.add_argument("--only-limited", action="store_true",
                    help="draw the buildings from those whose shading the default limits cut short")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    cfg = Config()
    cfg.paths.output_dir = str(args.workspace)
    cfg.batch.batch_output_dir = str(args.workspace / "batches")
    sm, bm = StockManager(cfg), BatchManager(cfg)
    variants = json.loads(args.variants) if args.variants else VARIANTS

    ref = sm.model_manifest(args.stock_id, args.reference)
    ref_dir = sm.stock_dir(args.stock_id) / "models" / args.reference
    if not (ref_dir / "results" / "latest" / "buildings.csv").exists():
        sm.aggregate_results(args.stock_id, args.reference)
    ref_table = _table(ref_dir / "results" / "latest" / "buildings.csv")
    ref_summary = json.loads((ref_dir / "results" / "latest" / "summary.json").read_text(encoding="utf-8"))
    ref_hash = {m["building_id"]: m["idf_sha256"] for m in ref["models"]}
    ids = [b for b in pick(ref["models"], args.sample, args.only_limited) if b in ref_table]
    ref_outputs = scan_runs(ref_dir / "runs", ids)
    whole = set(ids) == set(ref_hash)

    report = {
        "workspace": str(args.workspace), "stock_id": args.stock_id, "reference_model_set": args.reference,
        "reference_shading": ref.get("shading") or "default settings (model set made before they were recorded)",
        "buildings_in_reference": len(ref_hash), "buildings_compared": len(ids),
        "selection": ("all buildings" if whole else
                      f"{len(ids)} buildings evenly spaced by floor area"
                      + (" among those whose shading the default limits cut short" if args.only_limited else "")),
        "reference_electric_peak": ref_summary["district"]["peak_kw"]["electricity"] if whole else None,
        "variants": {},
    }
    if args.out.exists():
        report["variants"] = json.loads(args.out.read_text(encoding="utf-8")).get("variants", {})

    for name, settings in variants.items():
        if name in report["variants"]:
            continue
        set_id = f"{args.reference}__shading_{name}"
        print(f"== {name}: {settings}", flush=True)
        # a model set left by an interrupted run of this variant is made again
        shutil.rmtree(sm.stock_dir(args.stock_id) / "models" / set_id, ignore_errors=True)
        gen = sm.generate_models(args.stock_id, climate_zone=ref["climate_zone"], weather_file=ref.get("weather_file"),
                                 hvac=ref.get("hvac", "template"), building_ids=ids, model_set_id=set_id,
                                 shading=settings)
        man = sm.model_manifest(args.stock_id, set_id)
        changed = [m for m in man["models"] if m["idf_sha256"] != ref_hash[m["building_id"]]]
        run_dir = sm.stock_dir(args.stock_id) / "models" / set_id / "runs"
        t0 = time.perf_counter()
        outputs = {b: ref_outputs[b] for b in ids if b not in {m["building_id"] for m in changed}}
        if changed:
            res = asyncio.run(_simulate(bm, [{"idf_path": m["idf_path"], "label": m["building_id"]} for m in changed],
                                        man["weather_file"], args.workers, run_dir))
            print(f"{name}: {res['status']} {res['counts']}", flush=True)
            outputs.update({m["label"]: m for m in res["models"]})
        seconds = time.perf_counter() - t0
        summary = sm.aggregate_results(args.stock_id, set_id, outputs=outputs, make_map=False)
        var_table = _table(sm.stock_dir(args.stock_id) / "models" / set_id / "results" / "latest" / "buildings.csv")
        done = [b for b in ids if b in var_table]
        entry = {
            "settings": gen["shading"]["settings"],
            "shading": {k: gen["shading"][k] for k in ("buildings_with_shading", "surfaces_used", "surfaces_left_out",
                                                        "buildings_with_surfaces_left_out",
                                                        "buildings_with_neighbors_left_out")},
            "models_changed": len(changed), "models_simulated_s": round(seconds, 1),
            "buildings_with_results": len(done),
            **compare(ref_table, var_table, done, [m["building_id"] for m in changed if m["building_id"] in var_table]),
        }
        if whole:
            peak, ref_peak = summary["district"]["peak_kw"]["electricity"], report["reference_electric_peak"]
            entry["electric_peak"] = {**{k: peak[k] for k in ("kw", "month", "day", "hour")},
                                      "change_pct": _pct(peak["kw"], ref_peak["kw"])}
        report["variants"][name] = entry
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
        print(json.dumps({name: {k: entry[k] for k in ("models_changed", "total_kwh", "cooling_kwh", "heating_kwh")}},
                         default=str), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
