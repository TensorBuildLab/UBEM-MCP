#!/usr/bin/env python3
"""Collect per-building annual results from an URBANopt scenario run directory.

Usage (inside the container, python3 standard library only):
    python3 /work/collect_results.py \
        --run-dir /uo/campus/run/baseline_scenario \
        --mapping /work/project_inputs/building_mapping.csv \
        --ubem /work/input/ubem_mcp_campus_results.csv \
        --out-dir /work [--suffix _variant] [--copy-reports /work/urbanopt_reports]

Primary source of every energy number: the URBANopt default feature report
    <run-dir>/<feature_id>/feature_reports/default_feature_report.json
    reporting_periods[0]: electricity_kwh, natural_gas_kwh, total_site_energy_kwh,
    site_EUI_kwh_per_m2, end_uses.<fuel>_kwh.<end use>   (all already in kWh)
    program.conditioned_area_sqft -> urbanopt_floor_area_m2  (ft2 -> m2: x 0.09290304)
    program.floor_area_sqft       -> urbanopt_total_building_area_m2 (houses: includes the attic)
Cross-check source: the EnergyPlus SQL output of the same datapoint
    <run-dir>/<feature_id>/eplusout.sql, TabularDataWithStrings,
    report AnnualBuildingUtilityPerformanceSummary:
      'Site and Source Energy' / 'Total Site Energy' / 'Total Energy' [GJ]
      'End Uses' / 'Total End Uses' / 'Electricity', 'Natural Gas' [GJ]
      'Building Area' / 'Total Building Area' [m2]
    GJ -> kWh: x 277.7777778
"""
import argparse
import csv
import glob
import json
import os
import re
import shutil
import sqlite3

FT2_TO_M2 = 0.09290304
GJ_TO_KWH = 1e9 / 3.6e6

END_USES = ["heating", "cooling", "interior_lighting", "exterior_lighting",
            "interior_equipment", "exterior_equipment", "electric_vehicles", "fans",
            "pumps", "heat_rejection", "humidification", "heat_recovery",
            "water_systems", "refrigeration", "generators"]
FUELS = ["electricity_kwh", "natural_gas_kwh", "propane_kwh", "fuel_oil_kwh",
         "other_fuels_kwh", "district_cooling_kwh", "district_heating_water_kwh",
         "district_heating_steam_kwh"]


def sql_value(cur, report, table, row, col):
    cur.execute(
        "SELECT Value, Units FROM TabularDataWithStrings WHERE ReportName=? AND "
        "ReportForString='Entire Facility' AND TableName=? AND RowName=? AND ColumnName=?",
        (report, table, row, col))
    r = cur.fetchone()
    if not r:
        return None, None
    try:
        return float(r[0]), r[1]
    except ValueError:
        return None, r[1]


def read_sql(path):
    out = {}
    if not os.path.exists(path):
        return out
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    cur = con.cursor()
    rep = "AnnualBuildingUtilityPerformanceSummary"
    try:
        v, u = sql_value(cur, rep, "Site and Source Energy", "Total Site Energy", "Total Energy")
        out["sql_total_site_energy_kwh"] = v * GJ_TO_KWH if v is not None and u == "GJ" else None
        v, u = sql_value(cur, rep, "End Uses", "Total End Uses", "Electricity")
        out["sql_electricity_kwh"] = v * GJ_TO_KWH if v is not None and u == "GJ" else None
        v, u = sql_value(cur, rep, "End Uses", "Total End Uses", "Natural Gas")
        out["sql_natural_gas_kwh"] = v * GJ_TO_KWH if v is not None and u == "GJ" else None
        other = 0.0
        for col in ["Gasoline", "Diesel", "Coal", "Fuel Oil No 1", "Fuel Oil No 2", "Propane",
                    "Other Fuel 1", "Other Fuel 2", "District Cooling",
                    "District Heating Water", "District Heating Steam"]:
            v, u = sql_value(cur, rep, "End Uses", "Total End Uses", col)
            if v is not None and u == "GJ":
                other += v * GJ_TO_KWH
        out["sql_other_fuels_kwh"] = other
        v, u = sql_value(cur, rep, "Building Area", "Total Building Area", "Area")
        out["sql_total_building_area_m2"] = v if u == "m2" else None
        v, u = sql_value(cur, rep, "Building Area", "Net Conditioned Building Area", "Area")
        out["sql_net_conditioned_area_m2"] = v if u == "m2" else None
        cur.execute("SELECT Value FROM TabularDataWithStrings WHERE ReportName='SystemSummary' AND "
                    "TableName='Time Setpoint Not Met' AND RowName='Facility' AND "
                    "ColumnName IN ('During Occupied Heating','During Occupied Cooling') ORDER BY ColumnName")
        r = cur.fetchall()
        if len(r) == 2:
            out["sql_unmet_occ_cooling_hr"] = float(r[0][0])
            out["sql_unmet_occ_heating_hr"] = float(r[1][0])
        cur.execute("SELECT COUNT(*), MIN(FloorArea) FROM Zones")
        r = cur.fetchone()
        if r:
            out["n_thermal_zones"] = r[0]
            out["min_zone_floor_area_m2"] = round(r[1], 4) if r[1] is not None else None
        cur.execute("SELECT EnergyPlusVersion FROM Simulations LIMIT 1")
        r = cur.fetchone()
        out["energyplus_version"] = r[0] if r else None
    finally:
        con.close()
    return out


def hvac_from_osw(dp_dir):
    """Describe the HVAC system from the datapoint's own files."""
    in_osw = os.path.join(dp_dir, "in.osw")
    out_osw = os.path.join(dp_dir, "out.osw")
    info = {"hvac_system_requested": "", "hvac_system_as_built": "",
            "standards_building_type": "", "template_in_osw": ""}
    if not os.path.exists(in_osw):
        return info
    osw = json.load(open(in_osw))
    for s in osw["steps"]:
        a = s.get("arguments", {})
        if a.get("__SKIP__", False):
            continue
        m = s["measure_dir_name"]
        if m == "BuildResidentialModel":
            info["hvac_system_requested"] = "URBANopt residential default (not set in feature file)"
            parts = [f"heating: {a.get('heating_system_type')} ({a.get('heating_system_fuel')}, "
                     f"eff {a.get('heating_system_heating_efficiency')})",
                     f"cooling: {a.get('cooling_system_type')} "
                     f"({a.get('cooling_system_cooling_efficiency_type')} "
                     f"{a.get('cooling_system_cooling_efficiency')})",
                     f"heat pump: {a.get('heat_pump_type')}",
                     f"water heater: {a.get('water_heater_fuel_type')}",
                     f"mech vent: {a.get('mech_vent_fan_type')}"]
            info["hvac_system_as_built"] = "; ".join(parts)
            info["standards_building_type"] = f"OS-HPXML {a.get('geometry_unit_type')}"
        elif m == "create_bar_from_building_type_ratios":
            info["standards_building_type"] = a.get("bldg_type_a", "")
            info["template_in_osw"] = a.get("template", "")
        elif m == "create_typical_building_from_model" and a.get("add_hvac"):
            info["hvac_system_requested"] = a.get("system_type", "")
    if os.path.exists(out_osw) and info["hvac_system_requested"] == "Inferred":
        out = json.load(open(out_osw))
        found = []
        for s in out.get("steps", []):
            if s.get("measure_dir_name") != "create_typical_building_from_model":
                continue
            if not s.get("arguments", {}).get("add_hvac"):
                continue
            res = s.get("result", {})
            for msg in res.get("step_info", []):
                # openstudio-standards logs one line per system group, e.g.
                # "System type is PSZ-AC for Nonresidential building of size 17865 ft^2 and 1 stories, and lookups {...}"
                mm = re.match(r"System type is (.+?) for (\w+) building of size ([\d.]+) ft\^2 and (\d+) stories, and lookups (\{.*\})", msg)
                if mm:
                    lk = mm.group(5)
                    hs = re.search(r'"heating_source"=>"([^"]*)"', lk)
                    cs = re.search(r'"cooling_source"=>"([^"]*)"', lk)
                    sc = re.search(r'"size_category"=>"([^"]*)"', lk)
                    found.append(f"{mm.group(1)} [{mm.group(2).lower()}, {sc.group(1) if sc else '?'}, "
                                 f"heat {hs.group(1) if hs else '?'}, cool {cs.group(1) if cs else '?'}]")
        seen = []
        for f in found:
            if f not in seen:
                seen.append(f)
        info["hvac_system_as_built"] = " | ".join(seen)
    return info


def idf_hvac_summary(dp_dir):
    """Count the main HVAC object types in the EnergyPlus input actually simulated."""
    idf = os.path.join(dp_dir, "in.idf")
    if not os.path.exists(idf):
        return ""
    wanted = ["AirLoopHVAC", "AirLoopHVAC:UnitarySystem", "AirLoopHVAC:UnitaryHeatPump:AirToAir",
              "ZoneHVAC:PackagedTerminalAirConditioner", "ZoneHVAC:PackagedTerminalHeatPump",
              "ZoneHVAC:FourPipeFanCoil", "ZoneHVAC:UnitHeater", "ZoneHVAC:Baseboard:Convective:Electric",
              "ZoneHVAC:WaterToAirHeatPump", "AirTerminal:SingleDuct:VAV:Reheat",
              "AirTerminal:SingleDuct:ConstantVolume:NoReheat",
              "AirTerminal:SingleDuct:ParallelPIU:Reheat", "Coil:Cooling:DX:SingleSpeed",
              "Coil:Cooling:DX:TwoSpeed", "Coil:Cooling:Water", "Coil:Heating:Fuel",
              "Coil:Heating:Electric", "Coil:Heating:Water", "Coil:Heating:DX:SingleSpeed",
              "Chiller:Electric:EIR", "Boiler:HotWater", "CoolingTower:SingleSpeed",
              "CoolingTower:TwoSpeed", "CoolingTower:VariableSpeed", "WaterHeater:Mixed",
              "ZoneHVAC:IdealLoadsAirSystem", "Zone"]
    counts = {}
    # object headers start in column 0 in OpenStudio-written IDFs; field values are indented
    pat = re.compile(r"^([A-Za-z][A-Za-z0-9:]*),\s*$")
    with open(idf, errors="replace") as f:
        for line in f:
            m = pat.match(line)
            if m and m.group(1) in wanted:
                counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    return "; ".join(f"{k}={counts[k]}" for k in wanted if k in counts)


def failure_note(dp_dir):
    """Why a datapoint failed: first measure error in out.osw, else the EnergyPlus fatal."""
    out_osw = os.path.join(dp_dir, "out.osw")
    if os.path.exists(out_osw):
        out = json.load(open(out_osw))
        for s in out.get("steps", []):
            errs = s.get("result", {}).get("step_errors", [])
            if errs:
                return f"measure {s.get('measure_dir_name')}: {errs[0]}"[:600]
    err = os.path.join(dp_dir, "eplusout.err")
    if os.path.exists(err):
        last_severe = ""
        with open(err, errors="replace") as f:
            for line in f:
                if "** Severe  **" in line:
                    last_severe = line.split("** Severe  **", 1)[1].strip()
                if "**  Fatal  **" in line:
                    return ("EnergyPlus fatal error: " + last_severe)[:600]
    log = os.path.join(dp_dir, "run.log")
    if os.path.exists(log):
        with open(log, errors="replace") as f:
            for line in f:
                if "Found error in state" in line:
                    return line.strip()[:600]
    return ""


def run_seconds(dp_dir):
    out_osw = os.path.join(dp_dir, "out.osw")
    if not os.path.exists(out_osw):
        return None
    out = json.load(open(out_osw))
    try:
        from datetime import datetime
        fmt = "%Y%m%dT%H%M%SZ"
        return (datetime.strptime(out["completed_at"], fmt) -
                datetime.strptime(out["started_at"], fmt)).total_seconds()
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--mapping", required=True)
    ap.add_argument("--ubem", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--suffix", default="")
    ap.add_argument("--copy-reports", default="")
    ap.add_argument("--only-ids", default="", help="optional text file with feature ids to include")
    ap.add_argument("--subset-ids", default="",
                    help="optional text file with the feature ids of the stratified subset "
                         "(fills the column in_stratified_subset)")
    ap.add_argument("--summary", default="", help="optional path for a totals-by-archetype CSV")
    args = ap.parse_args()

    # run directories are named by URBANopt feature id; results are keyed by UBEM-MCP id
    mapping = {r["urbanopt_feature_id"]: r for r in csv.DictReader(open(args.mapping))}
    ubem = {r["building_id"]: r for r in csv.DictReader(open(args.ubem))}
    only = None
    if args.only_ids:
        only = [l.strip() for l in open(args.only_ids) if l.strip()]

    subset = None
    if args.subset_ids:
        subset = set(l.strip() for l in open(args.subset_ids) if l.strip())

    rows, eu_rows = [], []
    dps = sorted(d for d in os.listdir(args.run_dir)
                 if os.path.isdir(os.path.join(args.run_dir, d)) and d in mapping)
    if only is not None:
        dps = [d for d in dps if d in only]
    for fid in dps:
        dp = os.path.join(args.run_dir, fid)
        m = mapping[fid]
        bid = m["building_id"]
        status = ("finished" if os.path.exists(os.path.join(dp, "finished.job"))
                  else "failed" if os.path.exists(os.path.join(dp, "failed.job"))
                  else "not run")
        row = {
            "building_id": bid,
            "urbanopt_feature_id": fid,
            "ubem_mcp_archetype": m["ubem_mcp_archetype"],
            "urbanopt_building_type": m["urbanopt_building_type"],
            "urbanopt_template": m["urbanopt_template"],
            "simulation_status": status,
        }
        row["in_stratified_subset"] = "" if subset is None else ("yes" if fid in subset else "no")
        row.update(hvac_from_osw(dp))
        row["idf_hvac_objects"] = idf_hvac_summary(dp)
        row["input_floor_area_m2"] = float(m["gross_floor_area_m2"])
        # after `uo process --default` the report is in feature_reports/; before that it
        # only exists in the reporting measure's own run folder (same content).
        rep_path = os.path.join(dp, "feature_reports", "default_feature_report.json")
        if not os.path.exists(rep_path):
            cand = sorted(glob.glob(os.path.join(dp, "*_default_feature_reports", "default_feature_reports.json")))
            rep_path = cand[0] if cand else rep_path
        row["report_file"] = os.path.relpath(rep_path, args.run_dir) if os.path.exists(rep_path) else ""
        rp = None
        if status == "finished" and os.path.exists(rep_path):
            rep = json.load(open(rep_path))
            prog = rep.get("program", {})
            rp = rep["reporting_periods"][0]
            # program.floor_area_sqft is EnergyPlus "Total Building Area"; for the houses it
            # also contains the unconditioned vented attic (same footprint), i.e. it is twice
            # the conditioned floor area. program.conditioned_area_sqft is the EnergyPlus
            # "Net Conditioned Building Area" and is the area URBANopt uses for its own
            # site_EUI_kwh_per_m2. We use the conditioned area as "floor area used".
            fa = prog.get("floor_area_sqft")
            row["urbanopt_total_building_area_m2"] = round(fa * FT2_TO_M2, 2) if fa is not None else None
            ca = prog.get("conditioned_area_sqft")
            row["urbanopt_floor_area_m2"] = round(ca * FT2_TO_M2, 2) if ca is not None else None
            row["electricity_kwh"] = rp.get("electricity_kwh")
            row["natural_gas_kwh"] = rp.get("natural_gas_kwh")
            other = sum((rp.get(k) or 0.0) for k in FUELS if k not in ("electricity_kwh", "natural_gas_kwh"))
            row["other_fuels_kwh"] = other
            row["total_site_energy_kwh"] = rp.get("total_site_energy_kwh")
            row["site_eui_kwh_m2_reported"] = rp.get("site_EUI_kwh_per_m2")
            if row["urbanopt_floor_area_m2"]:
                row["site_eui_kwh_m2"] = round(row["total_site_energy_kwh"] / row["urbanopt_floor_area_m2"], 3)
                row["site_eui_kwh_m2_on_input_area"] = round(row["total_site_energy_kwh"] / row["input_floor_area_m2"], 3)
            for fuel in FUELS:
                eu = (rp.get("end_uses") or {}).get(fuel)
                if not eu:
                    continue
                if not any((eu.get(e) or 0.0) != 0.0 for e in END_USES):
                    continue
                r = {"building_id": bid, "ubem_mcp_archetype": m["ubem_mcp_archetype"],
                     "fuel": fuel.replace("_kwh", "")}
                for e in END_USES:
                    r[e + "_kwh"] = eu.get(e) or 0.0
                r["sum_end_uses_kwh"] = sum(r[e + "_kwh"] for e in END_USES)
                eu_rows.append(r)
        row.update(read_sql(os.path.join(dp, "eplusout.sql")) if status == "finished" else {})
        if rp is not None and row.get("sql_total_site_energy_kwh"):
            row["report_vs_sql_site_energy_pct"] = round(
                100.0 * (row["total_site_energy_kwh"] / row["sql_total_site_energy_kwh"] - 1.0), 4)
        if row.get("urbanopt_floor_area_m2"):
            row["floor_area_vs_input_pct"] = round(
                100.0 * (row["urbanopt_floor_area_m2"] / row["input_floor_area_m2"] - 1.0), 3)
        row["run_seconds"] = run_seconds(dp)
        row["failure_note"] = failure_note(dp) if status == "failed" else ""
        if status == "failed":
            row.update({k: v for k, v in read_sql(os.path.join(dp, "eplusout.sql")).items()
                        if k in ("n_thermal_zones", "min_zone_floor_area_m2", "energyplus_version")})
        u = ubem.get(bid, {})
        row["ubem_mcp_baseline_electricity_kwh"] = u.get("baseline_electricity_kwh")
        row["ubem_mcp_baseline_natural_gas_kwh"] = u.get("baseline_natural_gas_kwh")
        row["ubem_mcp_baseline_kwh"] = u.get("baseline_kwh")
        row["ubem_mcp_baseline_eui_kwh_m2"] = u.get("baseline_eui_kwh_m2")
        rows.append(row)

        if args.copy_reports and os.path.isdir(os.path.join(dp, "feature_reports")):
            dst = os.path.join(args.copy_reports, "feature_reports", bid)  # keyed by UBEM-MCP id
            os.makedirs(dst, exist_ok=True)
            # only the JSON report (annual values) is copied; the time-series CSV next to it
            # (4-26 MB per building, gas columns in kBtu) stays in the URBANopt run directory
            for fn in glob.glob(os.path.join(dp, "feature_reports", "default_feature_report*.json")):
                shutil.copy2(fn, dst)

    if args.copy_reports:
        os.makedirs(args.copy_reports, exist_ok=True)
        for fn in glob.glob(os.path.join(args.run_dir, "default_scenario_report.*")):
            shutil.copy2(fn, args.copy_reports)

    cols = ["building_id", "urbanopt_feature_id", "in_stratified_subset", "ubem_mcp_archetype", "urbanopt_building_type", "standards_building_type",
            "urbanopt_template", "template_in_osw", "hvac_system_requested", "hvac_system_as_built",
            "idf_hvac_objects", "input_floor_area_m2", "urbanopt_floor_area_m2",
            "urbanopt_total_building_area_m2", "floor_area_vs_input_pct", "electricity_kwh",
            "natural_gas_kwh", "other_fuels_kwh", "total_site_energy_kwh", "site_eui_kwh_m2",
            "site_eui_kwh_m2_reported", "site_eui_kwh_m2_on_input_area", "simulation_status",
            "failure_note", "run_seconds", "n_thermal_zones", "min_zone_floor_area_m2", "report_file", "sql_electricity_kwh", "sql_natural_gas_kwh", "sql_other_fuels_kwh",
            "sql_total_site_energy_kwh", "sql_total_building_area_m2", "sql_net_conditioned_area_m2",
            "report_vs_sql_site_energy_pct", "sql_unmet_occ_heating_hr", "sql_unmet_occ_cooling_hr",
            "energyplus_version", "ubem_mcp_baseline_electricity_kwh",
            "ubem_mcp_baseline_natural_gas_kwh", "ubem_mcp_baseline_kwh", "ubem_mcp_baseline_eui_kwh_m2"]
    out_csv = os.path.join(args.out_dir, f"urbanopt_campus_results{args.suffix}.csv")
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    eu_csv = os.path.join(args.out_dir, f"urbanopt_campus_end_uses{args.suffix}.csv")
    with open(eu_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["building_id", "ubem_mcp_archetype", "fuel"] +
                           [e + "_kwh" for e in END_USES] + ["sum_end_uses_kwh"])
        w.writeheader()
        w.writerows(eu_rows)

    fin = [r for r in rows if r["simulation_status"] == "finished" and r.get("total_site_energy_kwh") is not None]
    print(f"{len(rows)} datapoints, {len(fin)} finished with a report, "
          f"{sum(1 for r in rows if r['simulation_status'] == 'failed')} failed")

    def tot(key, rs):
        return sum(float(r[key]) for r in rs if r.get(key) not in (None, ""))
    print("URBANopt  electricity kWh: %.0f  gas kWh: %.0f  other: %.0f  site kWh: %.0f" % (
        tot("electricity_kwh", fin), tot("natural_gas_kwh", fin), tot("other_fuels_kwh", fin),
        tot("total_site_energy_kwh", fin)))
    print("UBEM-MCP  electricity kWh: %.0f  gas kWh: %.0f  site kWh: %.0f  (same building ids)" % (
        tot("ubem_mcp_baseline_electricity_kwh", fin), tot("ubem_mcp_baseline_natural_gas_kwh", fin),
        tot("ubem_mcp_baseline_kwh", fin)))
    print("floor area m2: input %.1f, URBANopt %.1f" % (
        tot("input_floor_area_m2", fin), tot("urbanopt_floor_area_m2", fin)))

    # totals by archetype (finished buildings only), URBANopt next to UBEM-MCP for the same ids
    groups = []
    archs = []
    for r in fin:
        if r["ubem_mcp_archetype"] not in archs:
            archs.append(r["ubem_mcp_archetype"])
    scopes = [("all simulated", fin)]
    if subset is not None:
        scopes.append(("stratified subset", [r for r in fin if r["in_stratified_subset"] == "yes"]))
    for scope, rs in scopes:
        for a in sorted(archs) + ["ALL"]:
            g = [r for r in rs if a == "ALL" or r["ubem_mcp_archetype"] == a]
            if not g:
                continue
            area_in = tot("input_floor_area_m2", g)
            area_uo = tot("urbanopt_floor_area_m2", g)
            groups.append({
                "scope": scope, "archetype": a, "n_buildings": len(g),
                "input_floor_area_m2": round(area_in, 1),
                "urbanopt_floor_area_m2": round(area_uo, 1),
                "urbanopt_electricity_kwh": round(tot("electricity_kwh", g)),
                "urbanopt_natural_gas_kwh": round(tot("natural_gas_kwh", g)),
                "urbanopt_site_energy_kwh": round(tot("total_site_energy_kwh", g)),
                "urbanopt_site_eui_kwh_m2": round(tot("total_site_energy_kwh", g) / area_uo, 1),
                "ubem_mcp_electricity_kwh": round(tot("ubem_mcp_baseline_electricity_kwh", g)),
                "ubem_mcp_natural_gas_kwh": round(tot("ubem_mcp_baseline_natural_gas_kwh", g)),
                "ubem_mcp_site_energy_kwh": round(tot("ubem_mcp_baseline_kwh", g)),
                # UBEM-MCP energy divided by the stock-file gross floor area (not UBEM-MCP's own
                # EUI column, which uses UBEM-MCP's modelled floor area)
                "ubem_mcp_site_energy_per_stock_gfa_kwh_m2": round(tot("ubem_mcp_baseline_kwh", g) / area_in, 1),
            })
    if args.summary and groups:
        with open(args.summary, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(groups[0].keys()))
            w.writeheader()
            w.writerows(groups)
    for g in groups:
        print("  %-18s %-25s n=%3d  UO el %9d gas %8d site %9d EUI %7.1f | UBEM el %9d gas %8d site %9d EUI %7.1f" % (
            g["scope"], g["archetype"], g["n_buildings"], g["urbanopt_electricity_kwh"],
            g["urbanopt_natural_gas_kwh"], g["urbanopt_site_energy_kwh"], g["urbanopt_site_eui_kwh_m2"],
            g["ubem_mcp_electricity_kwh"], g["ubem_mcp_natural_gas_kwh"], g["ubem_mcp_site_energy_kwh"],
            g["ubem_mcp_site_energy_per_stock_gfa_kwh_m2"]))
    print("wrote", out_csv, "and", eu_csv)


if __name__ == "__main__":
    main()
