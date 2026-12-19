"""
Run the DOE Commercial Reference Building models themselves in the installed
EnergyPlus version and compare them with their published results.

EnergyPlus ships the 16 reference buildings for new construction in Chicago
(ExampleFiles/RefBldg*New2004_Chicago.idf, climate zone 5A) and keeps them
running from version to version. This script simulates them with the Chicago
O'Hare TMY3 file that the reference results were made with and compares each
site energy use intensity (EUI) with the value published with the reference
buildings (v1.3_5.0), which the archetype library records.

Model and weather are the same on both sides, so the difference is what has
changed in EnergyPlus, and in the maintained example files, since the
reference results were published. Given the result of
validate_archetypes.py for the same climate zone (--archetypes), the script
also splits each archetype's difference from the published value into that
engine part and the part that comes from UBEM-MCP's simpler model:

    published  --(EnergyPlus version)-->  reference model rerun  --(model simplification)-->  archetype

Usage (inside the dev container, from src/):
    uv run python scripts/run_reference_models.py --out outputs/reference_models \
        [--archetypes outputs/validation/5A/validation.json] [--workers 4]
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ubem_mcp_server.config import Config
from ubem_mcp_server.urban.library import _commercial
from ubem_mcp_server.urban.results import annual_end_uses, find_sql

CLIMATE_ZONE = "5A"
VINTAGE = "post2004"
WEATHER = "USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw"
EXAMPLE_NAMES = {
    "full_service_restaurant": "FullServiceRestaurant", "hospital": "Hospital", "large_hotel": "LargeHotel",
    "large_office": "LargeOffice", "medium_office": "MediumOffice", "midrise_apartment": "MidriseApartment",
    "outpatient": "OutPatient", "primary_school": "PrimarySchool",
    "quick_service_restaurant": "QuickServiceRestaurant", "secondary_school": "SecondarySchool",
    "small_hotel": "SmallHotel", "small_office": "SmallOffice", "standalone_retail": "Stand-aloneRetail",
    "strip_mall": "StripMall", "supermarket": "SuperMarket", "warehouse": "Warehouse",
}


def _without(eui, end_use="refrigeration"):
    return sum(v for fuel in eui.values() for k, v in fuel.items() if k != end_use)


def _pct(a, b):
    return round(100.0 * (a / b - 1.0), 1) if a is not None and b else None


def run_one(job):
    archetype, idf, epw, out = job
    run_dir = Path(out) / archetype
    run_dir.mkdir(parents=True, exist_ok=True)
    # The example files write a SQLite file without the summary tables; ask for
    # them too (an output option, which does not change the simulation).
    text = Path(idf).read_text(encoding="latin-1")
    text, n = re.subn(r"(?im)^(\s*Output:SQLite,\s*)Simple\s*;", r"\1SimpleAndTabular;", text)
    if n != 1 and not re.search(r"(?im)^\s*Output:SQLite,\s*SimpleAndTabular\s*;", text):
        return {"archetype": archetype, "error": f"expected one Output:SQLite object in {idf}"}
    model = run_dir / "in.idf"
    err_path, timing = run_dir / "eplusout.err", run_dir / "simulation_seconds.txt"
    done = (model.exists() and model.read_text(encoding="latin-1") == text and timing.exists() and err_path.exists()
            and "EnergyPlus Completed Successfully" in err_path.read_text(errors="replace"))
    if not done:  # a finished run of the same model is not repeated
        model.write_text(text, encoding="latin-1")
        t0 = time.perf_counter()
        # --annual: the example files are set to run their design days only.
        subprocess.run(["energyplus", "--annual", "-w", str(epw), "-d", str(run_dir), str(model)],
                       capture_output=True, text=True, cwd=run_dir)
        timing.write_text(f"{time.perf_counter() - t0:.1f}")
    seconds = float(timing.read_text())
    err = err_path.read_text(errors="replace") if err_path.exists() else ""
    sql = find_sql(str(run_dir))
    if not sql or "EnergyPlus Completed Successfully" not in err:
        return {"archetype": archetype, "error": f"simulation failed; see {err_path}"}
    res = annual_end_uses(sql)
    area = res["total_area_m2"]
    eui = {fuel: {k: round(v / area, 2) for k, v in uses.items()} for fuel, uses in res["end_uses_mj"].items()}
    return {"archetype": archetype, "example_file": Path(idf).name, "total_area_m2": round(area, 1),
            "conditioned_area_m2": round(res["conditioned_area_m2"], 1), "simulation_s": round(seconds, 1),
            "rerun_end_uses": eui, "rerun_eui_no_refrigeration": round(_without(eui), 1)}


def summarize(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {"n": len(values), "median_abs_pct": round(statistics.median(abs(v) for v in values), 1),
            "mean_abs_pct": round(statistics.mean(abs(v) for v in values), 1),
            "mean_pct": round(statistics.mean(values), 1),
            "within_10_pct": sum(1 for v in values if abs(v) <= 10),
            "within_20_pct": sum(1 for v in values if abs(v) <= 20)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rerun the DOE reference building models in the installed EnergyPlus")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--archetypes", type=Path,
                    help=f"validation.json of validate_archetypes.py for climate zone {CLIMATE_ZONE} and the same weather")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)

    cfg = Config()
    install = Path(cfg.energyplus.idd_path).parent
    epw = install / "WeatherData" / WEATHER
    lib = _commercial()["archetypes"]
    jobs = []
    for archetype, name in EXAMPLE_NAMES.items():
        idf = install / "ExampleFiles" / f"RefBldg{name}New2004_Chicago.idf"
        if not idf.exists() or not epw.exists():
            raise FileNotFoundError(f"{idf} or {epw} not found in the EnergyPlus installation")
        jobs.append((archetype, idf, epw, str(args.out.resolve())))
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        rows = list(ex.map(run_one, jobs))

    archetype_eui = {}
    if args.archetypes:
        val = json.loads(args.archetypes.read_text())
        if val["summary"]["climate_zone"] != CLIMATE_ZONE or val["summary"]["weather"] != WEATHER:
            raise ValueError(f"{args.archetypes} is not for climate zone {CLIMATE_ZONE} with {WEATHER}")
        archetype_eui = {c["archetype"]: c["sim_eui_no_refrigeration"] for c in val["cases"]
                         if c["vintage"] == VINTAGE and "error" not in c}

    for r in rows:
        if "error" in r:
            continue
        published = lib[r["archetype"]]["vintages"][VINTAGE]["climate"][CLIMATE_ZONE]["reference_eui_mj_m2"]
        r["published_eui_no_refrigeration"] = round(_without(published), 1)
        r["published_floor_area_m2"] = lib[r["archetype"]]["vintages"][VINTAGE]["form"]["floor_area_m2"]
        r["engine_diff_pct"] = _pct(r["rerun_eui_no_refrigeration"], r["published_eui_no_refrigeration"])
        a = archetype_eui.get(r["archetype"])
        if a is not None:
            r["archetype_eui_no_refrigeration"] = a
            r["archetype_vs_published_pct"] = _pct(a, r["published_eui_no_refrigeration"])
            r["archetype_vs_rerun_pct"] = _pct(a, r["rerun_eui_no_refrigeration"])

    version = subprocess.run(["energyplus", "--version"], capture_output=True, text=True).stdout.strip()
    summary = {
        "energyplus": version, "climate_zone": CLIMATE_ZONE, "vintage": VINTAGE, "weather": WEATHER,
        "published": "Commercial Reference Buildings v1.3_5.0 summary workbooks (as in the archetype library)",
        "site_eui": "MJ/m2 of total building area, excluding refrigeration",
        "reference_models_rerun_vs_published": summarize([r.get("engine_diff_pct") for r in rows]),
        "archetype_vs_published": summarize([r.get("archetype_vs_published_pct") for r in rows]),
        "archetype_vs_reference_models_rerun": summarize([r.get("archetype_vs_rerun_pct") for r in rows]),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "reference_models.json").write_text(json.dumps({"summary": summary, "cases": rows}, indent=1))
    for r in rows:
        print(json.dumps({k: r.get(k) for k in ("archetype", "published_eui_no_refrigeration",
                                               "rerun_eui_no_refrigeration", "engine_diff_pct",
                                               "archetype_eui_no_refrigeration", "archetype_vs_rerun_pct",
                                               "simulation_s", "error")}))
    print(json.dumps(summary, indent=1))
    return 0 if all("error" not in r for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
