"""
Check that the worked examples' results still hold for the current code.

For each example's output folder, write a project record of every stock (the
recorded inputs and a hash of each model that was simulated), then rebuild the
stocks from that record and regenerate every model set with the current code
(`rerun_project_record`). EnergyPlus is deterministic, so a model set whose
regenerated models all match the simulated ones gives the same results; any
model that differs is listed.

With --simulate the regenerated model sets are also simulated and aggregated,
and the record of the rerun is compared with the original record
(`export_project_record` with compare_with): software and package versions,
input and weather file hashes, models, district results, and the per-building
and hourly result tables. This checks the results themselves, not only the
models. With --keep-record the original project record on disk is used as it
is (for example one written by an earlier release) instead of being written
again by the current code.

Usage (inside the dev container, from src/):
    uv run python scripts/verify_examples.py outputs/case_study:case_study \
        outputs/examples/measured/outputs:lqa_model,lqa_model_fuel --out outputs/paper/verify.json \
        [--simulate] [--keep-record] [--workers 4] [--suffix _verify]
"""

import argparse
import json
import sys
import time
from pathlib import Path


def check(output_dir: Path, stock_ids, simulate=False, keep_record=False, workers=None, suffix="_verify"):
    from ubem_mcp_server.api import UBEM

    u = UBEM(workspace=str(output_dir), output_dir=str(output_dir), raise_on_error=False)
    report = {}
    for i, sid in enumerate(stock_ids):
        if keep_record:
            record_path = str(output_dir / "stocks" / sid / "project_record.json")
            rec = {"ok": Path(record_path).is_file(), "record_path": record_path, "warnings": [],
                   "error": f"no project record at {record_path}"}
        else:
            rec = u.export_project_record(stock_id=sid)
        if not rec.get("ok"):
            report[sid] = {"error": rec.get("error")}
            continue
        t0 = time.perf_counter()
        rerun = u.rerun_project_record(record_path=rec["record_path"], id_suffix=f"{suffix}{i}", simulate=simulate,
                                       max_workers=workers)
        report[sid] = {
            "record": rec["record_path"], "record_warnings": rec.get("warnings"),
            "reproduced": rerun.get("reproduced"),
            "warnings": rerun.get("warnings"),
            "model_sets": [{k: ms.get(k) for k in ("model_set_id", "num_models", "identical", "different",
                                                     "different_buildings", "models_identical")}
                           for ms in rerun.get("model_sets") or []],
            "error": rerun.get("error"),
        }
        if not simulate or not rerun.get("ok"):
            continue
        batches = []
        for b in rerun.get("batches") or []:
            status = u.wait(b["batch_id"])
            agg = u.aggregate_stock_results(batch_id=b["batch_id"])
            batches.append({**b, "status": status.get("status"), "counts": status.get("counts"),
                            "aggregated": agg.get("ok"), "error": agg.get("error")})
        new = u.export_project_record(stock_id=rerun["stock_id"], compare_with=rec["record_path"])
        report[sid].update({
            "rerun_stock_id": rerun["stock_id"], "batches": batches, "rerun_record": new.get("record_path"),
            "comparison": new.get("comparison"), "comparison_warnings": new.get("warnings"),
            "results_reproduced": (new.get("comparison") or {}).get("results_reproduced"),
            "rerun_seconds": round(time.perf_counter() - t0, 1),
        })
    return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="+", help="output_dir:stock_id[,stock_id...]")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--simulate", action="store_true",
                    help="also simulate the regenerated models and compare the results with the record")
    ap.add_argument("--keep-record", action="store_true",
                    help="use the project record already on disk instead of writing it again")
    ap.add_argument("--workers", type=int)
    ap.add_argument("--suffix", default="_verify", help="appended (with a number) to the stock ids of the rerun")
    a = ap.parse_args(argv)
    full = {}
    for t in a.targets:
        folder, _, ids = t.partition(":")
        full[folder] = check(Path(folder).resolve(), [s for s in ids.split(",") if s], simulate=a.simulate,
                             keep_record=a.keep_record, workers=a.workers, suffix=a.suffix)
    text = json.dumps(full, indent=1, default=str)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8")
    print(text)
    bad = [sid for f in full.values() for sid, r in f.items()
           if not r.get("reproduced") or (a.simulate and not r.get("results_reproduced"))]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
