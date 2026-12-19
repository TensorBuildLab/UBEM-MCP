"""
Generate archetype EnergyPlus models for (part of) a building stock.

Each building becomes one IDF; every other building in the stock is a
potential neighbor for party walls and shading. A manifest records, per
building, the model path, the archetype parameters' provenance and every
modeling assumption, so results can be traced back.
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from shapely import STRtree, unary_union

from .idd import load_idd
from .library import data_sources, normalize_climate_zone, resolve, with_heating_fuel
from .modelgen import ModelBuilder, Neighbor, ShadingSettings, epw_location
from .stock import Building, BuildingStock


def generate_models(
    stock: BuildingStock,
    buildings: Sequence[Building],
    climate_zone: str,
    output_dir: str,
    idd_path: str,
    weather_file: Optional[str] = None,
    hvac: str = "template",
    param_hook: Optional[Callable] = None,
    shading: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """`param_hook(building, params) -> (params, applied)` may modify a
    building's archetype parameters (e.g. retrofit measures); `applied` is
    recorded in the manifest as the building's "retrofit". `shading` holds
    the neighbor-shading settings (see modelgen.ShadingSettings); the
    settings and what they left out are recorded in the manifest."""
    cz = normalize_climate_zone(climate_zone)
    settings = ShadingSettings.from_spec(shading)
    idd = load_idd(idd_path)
    location = epw_location(weather_file) if weather_file else None
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    all_buildings = stock.buildings
    tree = STRtree([b.footprint for b in all_buildings])
    # Neighbors are looked up within the shading radius; party walls need only
    # the buildings that touch, so a small radius is kept when shading is off.
    radius = settings.radius_m if settings.enabled else 0.0
    query_radius = max(radius, 1.0)
    # The outline of the stock. A building closer to it than the shading radius
    # may have neighbors outside the stock, which the models cannot see.
    hull = unary_union([b.footprint for b in all_buildings]).convex_hull
    edge = hull.exterior if hull.geom_type == "Polygon" else None
    entries: List[Dict[str, Any]] = []
    failures: List[Dict[str, str]] = []
    for b in buildings:
        try:
            near_idx = tree.query(b.footprint.buffer(query_radius))
            neighbors = [Neighbor(all_buildings[int(i)].footprint, all_buildings[int(i)].height_m,
                                  "height_m" in all_buildings[int(i)].inferred_fields)
                         for i in near_idx if all_buildings[int(i)].building_id != b.building_id]
            params = with_heating_fuel(resolve(b.archetype, b.vintage, cz), b.heating_fuel)
            applied: List[Dict[str, str]] = []
            if param_hook is not None:
                params, applied = param_hook(b, params)
            builder = ModelBuilder(idd, params, hvac=hvac, shading=settings)
            text = builder.build(b, neighbors, location)
            path = out / f"{b.building_id}.idf"
            path.write_text(text, encoding="utf-8")
            info = builder.info
            entries.append({
                "building_id": b.building_id,
                "idf_path": str(path),
                "archetype": b.archetype,
                "vintage": b.vintage,
                "num_floors": b.num_floors,
                "gross_floor_area_m2": round(b.gross_floor_area_m2, 1),
                "heating_fuel": {"Electricity": "electricity", "NaturalGas": "natural_gas"}.get(
                    params.heating_fuel, params.heating_fuel),
                **({"heating_fuel_from": "building data"} if b.heating_fuel else {}),
                "hvac_system": (params.hvac_system + ("_heat_pump" if params.heat_pump_heating_cop else "")
                                if hvac == "template" else "ideal_loads"),
                "zones": info.num_zones,
                "zoning": info.zoning,
                "floors_modeled": info.floors_modeled,
                "party_walls": info.party_walls,
                "shading_surfaces": info.shading_surfaces,
                "shading": {**info.shading,
                            "near_stock_edge": bool(settings.enabled and (
                                edge is None or b.footprint.distance(edge) < radius))},
                "windows": info.windows,
                "inferred_fields": list(b.inferred_fields),
                "notes": list(b.notes) + info.notes,
                "assumptions": params.assumptions,
                **({"retrofit": applied} if param_hook is not None else {}),
            })
        except Exception as e:  # noqa: BLE001 - one bad building must not stop the set
            failures.append({"building_id": b.building_id, "error": f"{type(e).__name__}: {e}"})

    manifest = {
        "created_at": datetime.now().isoformat(),
        "climate_zone": cz,
        "weather_file": weather_file,
        "hvac": hvac,
        "shading": shading_summary(settings, entries, len(stock.excluded)),
        "energyplus_idd_version": idd.version,
        "data_sources": data_sources(),
        "num_models": len(entries),
        "num_failed": len(failures),
        "models": entries,
        "failures": failures,
    }
    with open(out / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, default=str)
    return manifest


def shading_summary(settings: ShadingSettings, entries: List[Dict[str, Any]], num_excluded: int) -> Dict[str, Any]:
    """The shading settings of a model set and what they left out, over its models."""
    per = [e["shading"] for e in entries if e.get("shading")]
    used = sum(s["neighbors_used"] for s in per)
    out: Dict[str, Any] = {
        "settings": settings.to_dict(),
        "rule": ("other buildings of the stock within radius_m of the footprint (edge to edge), nearest first, "
                 "up to max_neighbors; each outline edge of at least min_edge_m is a vertical surface up to that "
                 "building's height; the nearest max_surfaces surfaces are kept; buildings that touch give party "
                 "walls and no shade"),
        "buildings": len(per),
        "buildings_with_shading": sum(1 for s in per if s["surfaces"]),
        "surfaces_used": sum(s["surfaces"] for s in per),
        "surfaces_left_out": sum(s["candidate_surfaces"] - s["surfaces"] for s in per),
        "buildings_with_surfaces_left_out": sum(1 for s in per if s["candidate_surfaces"] > s["surfaces"]),
        "buildings_with_neighbors_left_out": (sum(1 for s in per if s["neighbors_in_radius"] > s["neighbors_used"])
                                              if settings.enabled else 0),
        "buildings_near_stock_edge": sum(1 for s in per if s["near_stock_edge"]),
        "neighbor_heights_estimated_share": (round(sum(s["neighbors_with_estimated_height"] for s in per) / used, 3)
                                             if used else None),
        "not_represented": ["buildings outside the stock", "trees and terrain"]
                           + ([f"the {num_excluded} structure(s) excluded from the stock (see excluded.json)"]
                              if num_excluded else []),
    }
    return out


def shading_warnings(shading: Optional[Dict[str, Any]]) -> List[str]:
    """Plain-language warnings about shading that a user or assistant should see."""
    if not shading or not shading["settings"]["enabled"]:
        return ["neighbor shading is off (shading.enabled is false)"] if shading else []
    s, n, out = shading["settings"], shading["buildings"], []
    if shading["buildings_with_surfaces_left_out"]:
        out.append(f"shading: {shading['buildings_with_surfaces_left_out']} of {n} buildings have more than "
                   f"{s['max_surfaces']} neighbor walls within {s['radius_m']:g} m; the nearest {s['max_surfaces']} "
                   f"are modeled and {shading['surfaces_left_out']} farther walls are left out (raise "
                   f"shading.max_surfaces, or set it to null, to include them)")
    if shading["buildings_with_neighbors_left_out"]:
        out.append(f"shading: {shading['buildings_with_neighbors_left_out']} of {n} buildings have more than "
                   f"{s['max_neighbors']} buildings within {s['radius_m']:g} m; only the nearest "
                   f"{s['max_neighbors']} shade them")
    share = shading["neighbor_heights_estimated_share"]
    if share:
        out.append(f"shading: {share:.0%} of the neighbor heights used for shading are estimated "
                   f"(from floor counts or archetype defaults), not measured")
    if shading["buildings_near_stock_edge"]:
        out.append(f"shading: {shading['buildings_near_stock_edge']} of {n} buildings are within {s['radius_m']:g} m "
                   f"of the edge of the stock; buildings outside the stock cast no shade in the models, so load a "
                   f"wider area if they matter")
    return out


def summarize_manifest(manifest: Dict[str, Any], output_dir: str) -> Dict[str, Any]:
    from collections import Counter

    models = manifest["models"]
    shading = manifest.get("shading")
    return {
        "model_directory": output_dir,
        "manifest": os.path.join(output_dir, "manifest.json"),
        "climate_zone": manifest["climate_zone"],
        "hvac": manifest["hvac"],
        "num_models": manifest["num_models"],
        "num_failed": manifest["num_failed"],
        "failures": manifest["failures"][:10],
        "by_hvac_system": dict(Counter(m["hvac_system"] for m in models)),
        "by_zoning": dict(Counter(m.get("zoning") or "supplied model" for m in models)),
        "total_zones": sum(m.get("zones") or 0 for m in models),
        "buildings_with_party_walls": sum(1 for m in models if m.get("party_walls")),
        **({"shading": {k: v for k, v in shading.items() if k != "rule"},
            "warnings": shading_warnings(shading)} if shading else {}),
        **({"num_supplied": n} if (n := sum(1 for m in models if m.get("model_source") == "supplied")) else {}),
    }
