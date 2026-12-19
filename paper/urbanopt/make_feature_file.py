#!/usr/bin/env python3
"""Build an URBANopt feature file (GeoJSON) from the UBEM-MCP campus stock file.

Usage (inside the container, python3 standard library only):
    python3 /work/make_feature_file.py \
        --stock /work/input/ubem_mcp_campus_stock.geojson \
        --out-dir /work/project_inputs

Writes into --out-dir:
    campus_feature_file.json      URBANopt feature file with all 106 buildings
    building_mapping.csv          one row per building: UBEM-MCP inputs -> URBANopt inputs
    pilot_ids.txt                 URBANopt feature ids used for the pilot run
    subset_ids.txt                URBANopt feature ids of the stratified fallback subset

What is taken from UBEM-MCP (unchanged):
    footprint polygon (WGS84), number of stories, gross floor area (m2 -> ft2),
    footprint area (m2 -> ft2).
Everything else is an URBANopt default, except the inputs URBANopt requires and has
no default for (see README.md): template, and for houses number_of_bedrooms,
foundation_type and attic_type.
"""
import argparse
import csv
import json
import os

M2_TO_FT2 = 10.763910416709722  # 1 m2 = 10.7639 ft2 (URBANopt areas are in ft2)

WEATHER_FILENAME = "USA_AZ_Tucson.722740_TMYx.2011-2025.epw"
CLIMATE_ZONE = "2B"  # ASHRAE 169 zone for Tucson, passed to ChangeBuildingLocation

# URBANopt building_type enum values (urbanopt-geojson building_properties.json).
# The Baseline mapper then maps these to openstudio-standards prototype names
# (Baseline.rb, lookup_building_type):
#   Education      -> SecondarySchool
#   Food service   -> FullServiceRestaurant   (URBANopt has no quick-service type)
#   Lodging        -> SmallHotel if number_of_stories <= 3 else LargeHotel
#   Office         -> SmallOffice (<20,000 ft2 footprint) / MediumOffice / LargeOffice (>100,000 ft2)
ARCHETYPE_TO_UO_TYPE = {
    "single_family": "Single-Family Detached",
    "secondary_school": "Education",
    "full_service_restaurant": "Food service",
    "quick_service_restaurant": "Food service",
    "small_hotel": "Lodging",
    "medium_office": "Office",
    "small_office": "Office",
}
RESIDENTIAL_ARCHETYPES = {"single_family"}

# Oldest vintage offered by URBANopt.
COMMERCIAL_TEMPLATE = "DOE Ref Pre-1980"  # openstudio-standards template
# Oldest residential template in the URBANopt schema (IECC 2006). "Sep 2020" is the
# complete revision of the template (the "Apr 2022" revision removes appliances and
# has no HVAC rows).
RESIDENTIAL_TEMPLATE = "Residential IECC 2006 - Customizable Template Sep 2020"

# Inputs the residential (OpenStudio-HPXML) workflow requires and that UBEM-MCP
# does not have. Not URBANopt defaults; they are our assumptions.
RES_NUMBER_OF_BEDROOMS = 3
RES_FOUNDATION_TYPE = "slab"
RES_ATTIC_TYPE = "attic - vented"


def mapped_standards_type(uo_type, footprint_ft2, stories):
    """Replicates Baseline.rb lookup_building_type (ASHRAE branch), for the record only."""
    if uo_type == "Education":
        return "SecondarySchool"
    if uo_type == "Food service":
        return "FullServiceRestaurant"
    if uo_type == "Lodging":
        return "LargeHotel" if stories > 3 else "SmallHotel"
    if uo_type == "Office":
        if footprint_ft2 < 20000:
            return "SmallOffice"
        if footprint_ft2 > 100000:
            return "LargeOffice"
        return "MediumOffice"
    if uo_type == "Single-Family Detached":
        return "n/a (OpenStudio-HPXML single-family detached)"
    raise ValueError(uo_type)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--residential-template", default=RESIDENTIAL_TEMPLATE,
                    help="pass 'none' to leave the residential template out")
    ap.add_argument("--feature-file-name", default="campus_feature_file.json")
    args = ap.parse_args()

    with open(args.stock) as f:
        stock = json.load(f)
    origin_lon, origin_lat = stock["ubem_mcp"]["origin_lon_lat"]

    project = {
        "id": "ubem-mcp-campus-urbanopt",
        "name": "UBEM-MCP campus district (Tucson) in URBANopt",
        "surface_elevation": None,
        "import_surrounding_buildings_as_shading": None,
        "weather_filename": WEATHER_FILENAME,
        "tariff_filename": None,
        "climate_zone": CLIMATE_ZONE,
        "cec_climate_zone": None,
        # same run period convention as the URBANopt example feature file (full year)
        "begin_date": "2017-01-01T07:00:00.000Z",
        "end_date": "2017-12-31T07:00:00.000Z",
        "timesteps_per_hour": 1,  # URBANopt example/default value
        "default_template": COMMERCIAL_TEMPLATE,
    }

    features = [{
        "type": "Feature",
        "properties": {
            "id": "site_origin",
            "name": "Site Origin",
            "type": "Site Origin",
            "begin_date": project["begin_date"],
            "end_date": project["end_date"],
            "cec_climate_zone": None,
            "climate_zone": CLIMATE_ZONE,
            "default_template": COMMERCIAL_TEMPLATE,
            "import_surrounding_buildings_as_shading": None,
            "surface_elevation": None,
            "tariff_filename": None,
            "timesteps_per_hour": 1,
            "weather_filename": WEATHER_FILENAME,
        },
        "geometry": {"type": "Point", "coordinates": [origin_lon, origin_lat]},
    }]

    rows = []
    used_ids = set()
    for feat in stock["features"]:
        p = feat["properties"]
        bid = p["building_id"]
        arch = p["archetype"]
        # URBANopt feature id. Commercial buildings keep the UBEM-MCP id. Residential
        # buildings need an integer id: the BuildResidentialModel measure of URBANopt CLI
        # 1.3.0 declares 'urbanopt_feature_id' as an Integer argument and fails on
        # "way_872397693" ("passed argument has type 'String' while 'Integer' was expected").
        # We use the numeric part of the OSM id; the full UBEM-MCP id is kept as the name.
        if arch in RESIDENTIAL_ARCHETYPES:
            fid = bid.split("_")[-1]
            if not fid.isdigit() or int(fid) >= 2**31:
                raise ValueError(f"{bid}: cannot derive an int32 feature id")
        else:
            fid = bid
        if fid in used_ids:
            raise ValueError(f"duplicate feature id {fid}")
        used_ids.add(fid)
        uo_type = ARCHETYPE_TO_UO_TYPE[arch]
        stories = int(p["num_floors"])
        gfa_m2 = float(p["gross_floor_area_m2"])
        fp_m2 = float(p["footprint_area_m2"])
        gfa_ft2 = round(gfa_m2 * M2_TO_FT2, 2)
        fp_ft2 = round(fp_m2 * M2_TO_FT2, 2)
        if feat["geometry"]["type"] != "Polygon" or len(feat["geometry"]["coordinates"]) != 1:
            raise ValueError(f"{bid}: expected a single-ring Polygon")

        props = {
            "id": fid,
            "name": bid,
            "type": "Building",
            "building_type": uo_type,
            "floor_area": gfa_ft2,
            "footprint_area": fp_ft2,
            "number_of_stories": stories,
            "year_built": int(p["year_built"]),
        }
        if arch in RESIDENTIAL_ARCHETYPES:
            props.update({
                "number_of_stories_above_ground": stories,
                "number_of_bedrooms": RES_NUMBER_OF_BEDROOMS,
                "foundation_type": RES_FOUNDATION_TYPE,
                "attic_type": RES_ATTIC_TYPE,
            })
            if args.residential_template.lower() != "none":
                props["template"] = args.residential_template
            template = props.get("template", "(none)")
        else:
            props["template"] = COMMERCIAL_TEMPLATE
            template = COMMERCIAL_TEMPLATE
        # system_type / heating_system_fuel_type deliberately not set: URBANopt default.
        props["user_data"] = {
            "ubem_mcp_archetype": arch,
            "ubem_mcp_use": p.get("use"),
            "ubem_mcp_gross_floor_area_m2": gfa_m2,
            "ubem_mcp_footprint_area_m2": fp_m2,
        }
        features.append({"type": "Feature", "properties": props, "geometry": feat["geometry"]})
        rows.append({
            "building_id": bid,
            "urbanopt_feature_id": fid,
            "ubem_mcp_archetype": arch,
            "ubem_mcp_use": p.get("use") or "",
            "num_floors": stories,
            "footprint_area_m2": fp_m2,
            "gross_floor_area_m2": gfa_m2,
            "n_footprint_vertices": len(feat["geometry"]["coordinates"][0]),
            "urbanopt_building_type": uo_type,
            "urbanopt_floor_area_ft2": gfa_ft2,
            "urbanopt_footprint_area_ft2": fp_ft2,
            "urbanopt_template": template,
            "expected_standards_building_type": mapped_standards_type(uo_type, fp_ft2, stories),
        })

    os.makedirs(args.out_dir, exist_ok=True)
    out = {"type": "FeatureCollection", "project": project, "features": features}
    with open(os.path.join(args.out_dir, args.feature_file_name), "w") as f:
        json.dump(out, f, indent=1)

    with open(os.path.join(args.out_dir, "building_mapping.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # ---- pilot: one building per archetype (median floor area where there are several)
    #      plus two stress tests (the 372-vertex school footprint, the largest house).
    def by_arch(a):
        return sorted([r for r in rows if r["ubem_mcp_archetype"] == a],
                      key=lambda r: (r["gross_floor_area_m2"], r["building_id"]))

    pilot = []
    for a in ["medium_office", "small_office", "small_hotel", "full_service_restaurant",
              "quick_service_restaurant", "secondary_school", "single_family"]:
        lst = by_arch(a)
        pilot.append(lst[len(lst) // 2]["urbanopt_feature_id"])
    stress = [max(by_arch("secondary_school"), key=lambda r: r["n_footprint_vertices"])["urbanopt_feature_id"],
              by_arch("single_family")[-1]["urbanopt_feature_id"]]
    for s in stress:
        if s not in pilot:
            pilot.append(s)
    with open(os.path.join(args.out_dir, "pilot_ids.txt"), "w") as f:
        f.write("\n".join(pilot) + "\n")

    # ---- stratified fallback subset (only used if the full run would take too long):
    #      all restaurant/hotel/office buildings, every 3rd school and every 6th house
    #      when sorted by floor area.
    subset = [r["urbanopt_feature_id"] for r in rows
              if r["ubem_mcp_archetype"] not in ("secondary_school", "single_family")]
    subset += [r["urbanopt_feature_id"] for r in by_arch("secondary_school")[::3]][:10]
    subset += [r["urbanopt_feature_id"] for r in by_arch("single_family")[::6]][:10]
    with open(os.path.join(args.out_dir, "subset_ids.txt"), "w") as f:
        f.write("\n".join(subset) + "\n")

    n_res = sum(1 for r in rows if r["ubem_mcp_archetype"] in RESIDENTIAL_ARCHETYPES)
    print(f"wrote {len(rows)} buildings ({n_res} residential, {len(rows) - n_res} commercial)")
    print("pilot:", pilot)
    print("total gross floor area m2:", round(sum(r["gross_floor_area_m2"] for r in rows), 1))


if __name__ == "__main__":
    main()
