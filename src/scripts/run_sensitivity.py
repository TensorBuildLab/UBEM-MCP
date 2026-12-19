"""
Sensitivity of a retrofit case study to the assumptions that fill missing
building data: the construction year given to buildings without one, and the
archetype used for a use that has no DOE prototype (for example university
buildings).

Each case repeats the steps of scripts/run_case_study.py on a copy of the
input in which one assumption is changed and everything else is held fixed.
In an archetype case the floor count and height of the re-assigned buildings
are written from the reference stock, so only the archetype's constructions,
loads, schedules and systems change, not the geometry.

Cases:
    year:<YYYY>               buildings without a year built are given this year
    archetype:<from>=<to>     buildings that the reference stock models as <from> use <to>

Usage (inside the dev container, from src/):
    uv run python scripts/run_sensitivity.py --geojson agent_tests/fixtures/campus.geojson \
        --reference-year 1960 --out outputs/sensitivity --workers 4 \
        --cases year:1990 year:2010 archetype:secondary_school=medium_office \
        [--reference-result outputs/case_study/case_study.json] [--weather-cache outputs/case_study/weather]

A case whose result file already exists is not run again, so an interrupted
run can be resumed with the same command.
"""

import argparse
import asyncio
import json
import shutil
import sys
import time
from pathlib import Path

from run_case_study import ELECTRIFY, simulate

from ubem_mcp_server.batch_manager import BatchManager
from ubem_mcp_server.config import Config
from ubem_mcp_server.urban.stock import _feature_id, _safe_id, load_geojson
from ubem_mcp_server.urban.stock_manager import StockManager


def case_name(spec: str) -> str:
    return spec.replace(":", "_").replace("=", "_to_")


def case_input(spec: str, geojson: Path, reference_year: int, out_dir: Path):
    """(GeoJSON path, default year, description) for one case."""
    kind, _, value = spec.partition(":")
    if kind == "year":
        return geojson, int(value), f"buildings without a year built treated as built in {int(value)}"
    if kind == "archetype":
        old, _, new = value.partition("=")
        if not old or not new:
            raise ValueError(f"Expected archetype:<from>=<to>, got {spec!r}")
        reference = {b.building_id: b for b in load_geojson(str(geojson), default_year=reference_year).buildings}
        data = json.loads(geojson.read_text(encoding="utf-8"))
        changed = 0
        for i, feat in enumerate(data["features"]):
            props = feat.setdefault("properties", {})
            # The loader's own id rule, so features match the reference stock.
            b = reference.get(_safe_id(_feature_id(feat, props, None, i)))
            if b is None or b.archetype != old:
                continue
            props.update({"archetype": new, "num_floors": b.num_floors, "height_m": round(b.height_m, 3)})
            changed += 1
        if not changed:
            raise ValueError(f"No building of the reference stock is modeled as {old!r}")
        path = out_dir / "input.geojson"
        out_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path, reference_year, (f"the {changed} buildings modeled as {old} use the {new} archetype instead "
                                      f"(same floors and height)")
    raise ValueError(f"Unknown case {spec!r}; use year:<YYYY> or archetype:<from>=<to>")


def run_case(geojson: Path, default_year: int, out: Path, workers: int, scenario: dict, weather_cache: Path = None):
    """The steps of run_case_study.py; returns what it writes to case_study.json."""
    out.mkdir(parents=True, exist_ok=True)
    if weather_cache and not (out / "weather").exists():
        shutil.copytree(weather_cache, out / "weather")
    cfg = Config()
    cfg.paths.output_dir = str(out)
    cfg.batch.batch_output_dir = str(out / "batches")
    sm, bm = StockManager(cfg), BatchManager(cfg)
    stock_id = "case_study"
    timings = {}
    t0 = time.perf_counter()
    stock = sm.load_from_file(str(geojson), stock_id=stock_id, default_year=default_year)
    weather = sm.resolve_weather(stock_id)
    timings["intake_and_weather_s"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    base = sm.generate_models(stock_id, model_set_id="baseline")
    base_summary = asyncio.run(simulate(sm, bm, stock_id, base["model_set_id"], workers))
    timings["baseline_s"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    scen = sm.generate_scenario(stock_id, base["model_set_id"], scenario)
    asyncio.run(simulate(sm, bm, stock_id, scen["model_set_id"], workers))
    timings["scenario_s"] = time.perf_counter() - t0
    comparison = sm.compare_scenario(stock_id, scen["model_set_id"])
    result = {"stock": stock, "weather": weather, "scenario": scenario,
              "timings_s": {k: round(v, 1) for k, v in timings.items()},
              "baseline": base_summary, "comparison": comparison}
    (out / "case_study.json").write_text(json.dumps(result, indent=1, default=str))
    return result


def _peak(p: dict) -> dict:
    return {"kw": round(p["kw"], 1), "month": p["month"], "day": p["day"], "hour": p["hour"]}


def summarize(result: dict) -> dict:
    d = result["comparison"]["district"]
    peak = d["peak_kw"]["electricity"]
    stock = result["stock"]
    return {
        "buildings": stock["num_buildings"],
        "by_archetype": stock["by_archetype"],
        "by_vintage": stock["by_vintage"],
        "gross_floor_area_m2": stock["total_gross_floor_area_m2"],
        "weather_epw_sha256": result["weather"].get("epw_sha256"),
        "baseline_kwh": d["baseline_kwh"],
        "scenario_kwh": d["scenario_kwh"],
        "savings_pct": round(d["savings_pct"], 2),
        "electricity_change_pct": round(d["by_fuel"]["electricity"]["change_pct"], 2),
        "natural_gas_change_pct": round(d["by_fuel"]["natural_gas"]["change_pct"], 2),
        "baseline_electric_peak": _peak(peak["baseline"]),
        "scenario_electric_peak": _peak(peak["scenario"]),
        "electric_peak_change_pct": round(100 * (peak["scenario"]["kw"] / peak["baseline"]["kw"] - 1), 2),
        "savings_pct_by_archetype": {k: round(v["savings_pct"], 2)
                                     for k, v in result["comparison"]["by_archetype"].items()},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sensitivity of a retrofit case study to assumed year built and archetype")
    ap.add_argument("--geojson", type=Path, required=True)
    ap.add_argument("--reference-year", type=int, required=True,
                    help="default year of the reference case (and of the archetype cases)")
    ap.add_argument("--cases", nargs="+", required=True)
    ap.add_argument("--scenario", type=Path, help="scenario JSON (default: the electrification package)")
    ap.add_argument("--reference-result", type=Path, help="case_study.json of the reference case, for the summary")
    ap.add_argument("--weather-cache", type=Path, help="a weather/ folder of an earlier run, reused instead of downloading")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    scenario = json.loads(args.scenario.read_text()) if args.scenario else ELECTRIFY
    args.out.mkdir(parents=True, exist_ok=True)
    summary = {"input": str(args.geojson), "reference_year": args.reference_year, "scenario": scenario, "cases": {}}
    if args.reference_result:
        ref = json.loads(args.reference_result.read_text())
        summary["cases"]["reference"] = {
            "description": f"as published: buildings without a year built treated as built in {args.reference_year}",
            **summarize(ref)}
    for spec in args.cases:
        name = case_name(spec)
        out = args.out / name
        geojson, year, description = case_input(spec, args.geojson, args.reference_year, out)
        done = out / "case_study.json"
        if done.exists():
            result = json.loads(done.read_text())
        else:
            print(f"== {name}: {description}", flush=True)
            result = run_case(geojson, year, out, args.workers, scenario, args.weather_cache)
        summary["cases"][name] = {"description": description, "timings_s": result.get("timings_s"),
                                  **summarize(result)}
        (args.out / "sensitivity.json").write_text(json.dumps(summary, indent=1, default=str))
        print(json.dumps({name: {k: summary["cases"][name][k] for k in (
            "savings_pct", "baseline_electric_peak", "scenario_electric_peak", "electric_peak_change_pct")}}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
