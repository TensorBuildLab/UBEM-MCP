"""
Compare the URBANopt results for the campus sample with UBEM-MCP's results for
the same buildings.

Reads urbanopt_campus_results.csv (one row per building, written by
collect_results.py, with UBEM-MCP's published baseline next to it) and the
three supplementary result files, and writes comparison.json: sums and ratios
by archetype, for the buildings that both tools model with the same DOE
prototype, and for all finished buildings.

    python compare.py [folder with the result files] [output.json]
"""

import csv
import json
import statistics
import sys
from pathlib import Path

HERE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "comparison.json"

# UBEM-MCP archetype -> does URBANopt's standard mapper use the same DOE prototype?
SAME_PROTOTYPE = {"medium_office": True, "small_office": True, "full_service_restaurant": True,
                  "secondary_school": True, "quick_service_restaurant": False, "small_hotel": False,
                  "single_family": False}


def rows(name):
    with open(HERE / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(r, key):
    try:
        return float(r[key])
    except (KeyError, ValueError):
        return None


def group(rs):
    uo = sum(num(r, "total_site_energy_kwh") for r in rs)
    ub = sum(num(r, "ubem_mcp_baseline_kwh") for r in rs)
    area = sum(num(r, "input_floor_area_m2") for r in rs)
    ratios = [num(r, "total_site_energy_kwh") / num(r, "ubem_mcp_baseline_kwh") for r in rs]
    return {"buildings": len(rs), "floor_area_m2": round(area, 1),
            "urbanopt_kwh": round(uo), "ubem_mcp_kwh": round(ub),
            "urbanopt_eui_kwh_m2": round(uo / area, 1), "ubem_mcp_eui_kwh_m2": round(ub / area, 1),
            "difference_pct": round(100 * (uo / ub - 1), 1),
            "per_building_difference_pct": {"min": round(100 * (min(ratios) - 1), 1),
                                            "max": round(100 * (max(ratios) - 1), 1),
                                            "median": round(100 * (statistics.median(ratios) - 1), 1)},
            "urbanopt_electricity_kwh": round(sum(num(r, "electricity_kwh") for r in rs)),
            "urbanopt_natural_gas_kwh": round(sum(num(r, "natural_gas_kwh") for r in rs)),
            "ubem_mcp_electricity_kwh": round(sum(num(r, "ubem_mcp_baseline_electricity_kwh") for r in rs)),
            "ubem_mcp_natural_gas_kwh": round(sum(num(r, "ubem_mcp_baseline_natural_gas_kwh") for r in rs)),
            "urbanopt_median_run_s": round(statistics.median(num(r, "run_seconds") for r in rs)),
            "urbanopt_median_zones": statistics.median(num(r, "n_thermal_zones") for r in rs),
            "urbanopt_prototypes": sorted({r["standards_building_type"] for r in rs}),
            "urbanopt_templates": sorted({r["urbanopt_template"] for r in rs}),
            "urbanopt_hvac": sorted({r["hvac_system_as_built"].split(" [")[0] for r in rs})}


def main():
    main_rows = rows("urbanopt_campus_results.csv")
    done = [r for r in main_rows if r["simulation_status"] == "finished"]
    failed = [r for r in main_rows if r["simulation_status"] != "finished"]
    by = {}
    for r in done:
        by.setdefault(r["ubem_mcp_archetype"], []).append(r)
    same = [r for r in done if SAME_PROTOTYPE[r["ubem_mcp_archetype"]]]
    nonres = [r for r in done if r["ubem_mcp_archetype"] != "single_family"]
    out = {
        "versions": {"urbanopt_cli": "1.3.0", "openstudio": "3.10.0", "energyplus": sorted({r["energyplus_version"]
                                                                                           for r in done})[0],
                     "openstudio_standards": "0.8.2", "ubem_mcp": "1.0.0 (published campus results)",
                     "ubem_mcp_energyplus": "26.1.0"},
        "sample": {"requested": len(main_rows), "finished": len(done),
                   "failed": [{"building_id": r["building_id"], "archetype": r["ubem_mcp_archetype"],
                               "note": r["failure_note"]} for r in failed],
                   "district_buildings": 106,
                   "selection": "all restaurants, the hotel and the offices (9); 10 of the 31 buildings modeled as "
                                "secondary schools and 10 of the 66 houses, spread over floor area"},
        "by_archetype": {k: {**group(v), "same_doe_prototype_in_both_tools": SAME_PROTOTYPE[k]}
                         for k, v in sorted(by.items())},
        "same_doe_prototype": group(same),
        "non_residential": group(nonres),
        "all_finished": group(done),
        "urbanopt_run_time_s": {"sum": round(sum(num(r, "run_seconds") for r in done)),
                                "median_school": round(statistics.median(
                                    num(r, "run_seconds") for r in by["secondary_school"]))},
    }
    sup = {}
    proto = rows("supplementary/urbanopt_campus_results_prototype_variant.csv")
    q = [r for r in proto if r["ubem_mcp_archetype"] == "quick_service_restaurant"]
    sup["quick_service_prototype_forced"] = group(q)
    hotel = [r for r in proto if r["ubem_mcp_archetype"] == "small_hotel"][0]
    sup["small_hotel_prototype_forced"] = {
        "usable": False, "conditioned_area_m2": num(hotel, "sql_net_conditioned_area_m2"),
        "input_floor_area_m2": num(hotel, "input_floor_area_m2"),
        "note": "only part of the building received HVAC in the generated model, so the result is not comparable"}
    sup["houses_hpxml_defaults_year_1960"] = group(rows("supplementary/urbanopt_campus_results_res_no_template.csv"))
    sup["failed_restaurant_short_edge_removed"] = group(rows("supplementary/urbanopt_campus_results_short_edge_fix.csv"))
    out["supplementary"] = sup
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for k, v in out["by_archetype"].items():
        print(f"{k:26s} n={v['buildings']:2d}  URBANopt {v['urbanopt_kwh'] / 1e6:6.3f} GWh  UBEM-MCP "
              f"{v['ubem_mcp_kwh'] / 1e6:6.3f} GWh  {v['difference_pct']:+6.1f}%  "
              f"({v['per_building_difference_pct']['min']:+.0f} to {v['per_building_difference_pct']['max']:+.0f}%)")
    for k in ("same_doe_prototype", "non_residential", "all_finished"):
        v = out[k]
        print(f"{k:26s} n={v['buildings']:2d}  URBANopt {v['urbanopt_kwh'] / 1e6:6.3f} GWh  UBEM-MCP "
              f"{v['ubem_mcp_kwh'] / 1e6:6.3f} GWh  {v['difference_pct']:+6.1f}%")
    for k, v in sup.items():
        if "difference_pct" in v:
            print(f"supp {k:34s} n={v['buildings']:2d}  {v['urbanopt_eui_kwh_m2']:7.1f} vs {v['ubem_mcp_eui_kwh_m2']:7.1f} "
                  f"kWh/m2  {v['difference_pct']:+6.1f}%")


if __name__ == "__main__":
    main()
