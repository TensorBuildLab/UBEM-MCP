"""Project records: recipes, hashes, software versions, export and rerun."""

import asyncio
import json
import os
from pathlib import Path

import pytest

from ubem_mcp_server.config import Config
from ubem_mcp_server.urban import record

from .test_data_mode import INVENTORY
from .test_urban_stock import _manager

EPW = str(Path(__file__).parent.parent / "sample_files" / "USA_CA_San.Francisco.Intl.AP.724940_TMY3.epw")
needs_idd = pytest.mark.skipif(not os.path.exists(Config().energyplus.idd_path),
                               reason="EnergyPlus IDD not installed")

PARCELS = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "geometry": f["geometry"], "properties": {"PID": f["properties"]["id"], "YR": "1962"}}
    for f in INVENTORY["features"] if f["properties"]["id"] == "h1"]}


def _project(tmp_path):
    """data load -> enrich -> assign_archetypes -> weather -> baseline -> scenario."""
    (tmp_path / "inventory.geojson").write_text(json.dumps(INVENTORY))
    (tmp_path / "parcels.geojson").write_text(json.dumps(PARCELS))
    mgr = _manager(tmp_path)
    mgr.load_from_file(str(tmp_path / "inventory.geojson"), stock_id="inv", mode="data", license="CC0-1.0")
    mgr.enrich("inv", str(tmp_path / "parcels.geojson"), {"year_built": "YR"}, new_stock_id="inv_parcels",
               layer_license="public domain")
    mgr.assign_archetypes("inv_parcels", new_stock_id="inv_model", default_year=1970)
    mgr.resolve_weather("inv_model", weather_file=EPW)
    mgr.generate_models("inv_model", model_set_id="baseline")
    mgr.generate_scenario("inv_model", "baseline", {"name": "led", "measures": [{"type": "lighting",
                                                                                "reduction": 0.4}], "seed": 1})
    return mgr


def test_sha256_and_combined_hash(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("abc")
    assert record.sha256_file(str(f)) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert record.sha256_file(str(tmp_path / "missing")) is None
    assert record.combined_hash({"a": "1", "b": "2"}) == record.combined_hash({"b": "2", "a": "1"})
    assert record.combined_hash({"a": "1"}) != record.combined_hash({"a": "2"})


def test_software_versions_name_energyplus_and_library():
    cfg = Config()
    sv = record.software_versions(cfg.energyplus.idd_path)
    assert sv["ubem_mcp"] and sv["python"]
    assert len(sv["archetype_library"]["sha256"]) == 64
    assert all(sv["archetype_library"]["files"].values())
    if os.path.exists(cfg.energyplus.idd_path):
        assert sv["energyplus"]["idd_version"] and sv["energyplus"]["idd_build"]
    other = json.loads(json.dumps(sv))
    other["energyplus"]["idd_version"] = "9.9.9"
    assert any("EnergyPlus differs" in d for d in record.compare_software(other, sv))
    assert record.compare_software(sv, sv) == []


def test_library_hash_does_not_depend_on_line_endings():
    lib = record.software_versions(Config().energyplus.idd_path)["archetype_library"]
    assert len(lib["content_sha256"]) == 64 and set(lib["files_lf"]) == set(lib["files"])
    # A record from before 1.1.0, made from a checkout that had CRLF line endings in one file.
    name = sorted(lib["files"])[0]
    old = {"files": {**lib["files_lf"], name: lib["files_crlf"][name]}}
    old["sha256"] = record.combined_hash(old["files"])
    assert old["sha256"] != lib["sha256"] or lib["files"][name] == lib["files_crlf"][name]
    assert record.same_library(old, lib)
    assert record.compare_software({"archetype_library": old}, {"archetype_library": lib}) == []
    changed = {"files": {**old["files"], name: "0" * 64}, "sha256": "1" * 64}
    assert not record.same_library(changed, lib)
    assert any("archetype library differs" in d
               for d in record.compare_software({"archetype_library": changed}, {"archetype_library": lib}))


def test_every_step_stores_a_recipe_with_input_hashes(tmp_path):
    (tmp_path / "inventory.geojson").write_text(json.dumps(INVENTORY))
    (tmp_path / "parcels.geojson").write_text(json.dumps(PARCELS))
    mgr = _manager(tmp_path)
    mgr.load_from_file(str(tmp_path / "inventory.geojson"), stock_id="inv", mode="data")
    mgr.enrich("inv", str(tmp_path / "parcels.geojson"), {"year_built": "YR"}, new_stock_id="inv2")
    mgr.assign_archetypes("inv2", new_stock_id="inv3", default_year=1970)

    load = mgr.get_meta("inv")["recipe"]
    assert load["op"] == "load" and load["args"]["loader_options"] == {"mode": "data"}
    assert load["inputs"][0]["sha256"] == record.sha256_file(str(tmp_path / "inventory.geojson"))
    enrich = mgr.get_meta("inv2")["recipe"]
    assert enrich["op"] == "enrich" and enrich["parent"] == "inv" and enrich["args"]["field_map"] == {"year_built": "YR"}
    assert enrich["inputs"][0]["sha256"] == record.sha256_file(str(tmp_path / "parcels.geojson"))
    assert mgr.get_meta("inv3")["recipe"] == {"op": "assign_archetypes", "args": {"default_year": 1970},
                                              "inputs": [], "parent": "inv2"}
    assert mgr.lineage("inv3") == ["inv", "inv2", "inv3"]


@needs_idd
def test_project_record_covers_lineage_models_and_software(tmp_path):
    mgr = _project(tmp_path)
    base = mgr.model_manifest("inv_model", "baseline")
    assert base["recipe"]["op"] == "generate_models"
    assert base["recipe"]["inputs"][0]["sha256"] == record.sha256_file(EPW)
    assert all(m["idf_sha256"] == record.sha256_file(m["idf_path"]) for m in base["models"])
    assert base["software"]["archetype_library"]["sha256"]
    scen = mgr.model_manifest("inv_model", "baseline__led")
    assert scen["recipe"]["op"] == "generate_scenario" and scen["recipe"]["args"]["scenario"]["seed"] == 1

    out = mgr.project_record("inv_model")
    assert out["steps"] == ["inv", "inv_parcels", "inv_model"]
    assert {m["model_set_id"] for m in out["model_sets"]} == {"baseline", "baseline__led"}
    assert out["warnings"] == [] and out["software"]["archetype_library_sha256"]
    rec = json.loads(Path(out["record_path"]).read_text())
    assert rec["steps"][-1]["weather"]["epw_sha256"] == record.sha256_file(EPW)
    assert len(rec["model_sets"][0]["idf_sha256"]) == base["num_models"]
    assert "CC0-1.0" in json.dumps(rec["sources"])


@needs_idd
def test_rerun_reproduces_identical_models(tmp_path):
    mgr = _project(tmp_path)
    path = mgr.project_record("inv_model")["record_path"]
    out = mgr.rerun_record(path)
    assert out["stock_ids"] == {"inv": "inv_rerun", "inv_parcels": "inv_parcels_rerun",
                                "inv_model": "inv_model_rerun"}
    assert out["reproduced"] is True, out["warnings"]
    for ms in out["model_sets"]:
        assert ms["different"] == 0 and ms["identical"] == ms["num_models"] > 0
    assert mgr.get("inv_parcels_rerun").get("h1").year_built == 1962


@needs_idd
def test_rerun_warns_when_an_input_changed(tmp_path):
    mgr = _project(tmp_path)
    path = mgr.project_record("inv_model")["record_path"]
    changed = json.loads((tmp_path / "parcels.geojson").read_text())
    changed["features"][0]["properties"]["YR"] = "2010"
    (tmp_path / "parcels.geojson").write_text(json.dumps(changed))
    out = mgr.rerun_record(path, id_suffix="_v2")
    assert out["reproduced"] is False
    assert any("attribute layer" in w and "changed" in w for w in out["warnings"])
    assert any("differ from the record" in w for w in out["warnings"])


def test_rerun_refuses_missing_or_old_records(tmp_path):
    mgr = _manager(tmp_path)
    with pytest.raises(FileNotFoundError):
        mgr.rerun_record(str(tmp_path / "nope.json"))
    (tmp_path / "old.json").write_text(json.dumps({"record_version": 0}))
    with pytest.raises(ValueError, match="version"):
        mgr.rerun_record(str(tmp_path / "old.json"))


@needs_idd
def test_record_tools_through_mcp(tmp_path, monkeypatch):
    from ubem_mcp_server import server

    mgr = _project(tmp_path)
    monkeypatch.setattr(server, "stock_manager", mgr)

    async def run():
        _, rec = await server.mcp.call_tool("export_project_record", {"stock_id": "inv_model"})
        assert rec["ok"] and rec["steps"][-1] == "inv_model"
        _, rerun = await server.mcp.call_tool("rerun_project_record",
                                              {"record_path": rec["record_path"], "id_suffix": "_mcp"})
        assert rerun["ok"] and rerun["reproduced"] and rerun["stock_id"] == "inv_model_mcp"
        _, bad = await server.mcp.call_tool("export_project_record", {"stock_id": "nope"})
        assert bad["ok"] is False and bad["error_type"] == "not_found"
    asyncio.run(run())


@needs_idd
def test_rerun_with_simulate_submits_one_batch_per_model_set(tmp_path, monkeypatch):
    from ubem_mcp_server import server

    mgr = _project(tmp_path)
    monkeypatch.setattr(server, "stock_manager", mgr)
    submitted = []

    def fake_submit(**kw):
        submitted.append(kw)
        return {"batch_id": f"b{len(submitted)}"}

    monkeypatch.setattr(server.batch_manager, "submit_batch", fake_submit)

    async def run():
        path = mgr.project_record("inv_model")["record_path"]
        _, out = await server.mcp.call_tool("rerun_project_record", {"record_path": path, "simulate": True})
        assert out["ok"] and [b["model_set_id"] for b in out["batches"]] == ["baseline", "baseline__led"]
        assert any("get_batch_status" in s for s in out["next_steps"])
    asyncio.run(run())
    assert submitted[0]["weather_file"] == EPW
    assert submitted[0]["metadata"] == {"stock_id": "inv_model_rerun", "model_set_id": "baseline"}
    assert submitted[0]["output_directory"].endswith("models/baseline/runs")


# --------------------------------------------------------------------------- #
# Shading settings in manifests and records; comparing two records
# --------------------------------------------------------------------------- #

@needs_idd
def test_shading_settings_are_recorded_inherited_and_rerun(tmp_path):
    mgr = _project(tmp_path)
    base = mgr.model_manifest("inv_model", "baseline")
    assert base["shading"]["settings"] == {"enabled": True, "radius_m": 60.0, "max_neighbors": 20,
                                           "max_surfaces": 60, "min_edge_m": 2.0}
    assert base["recipe"]["args"]["shading"] == base["shading"]["settings"]
    assert all({"neighbors_in_radius", "surfaces", "near_stock_edge"} <= set(m["shading"]) for m in base["models"])
    assert base["shading"]["buildings_near_stock_edge"] == len(base["models"])  # a small stock: all near its edge
    assert any("excluded from the stock" in x for x in base["shading"]["not_represented"])

    out = mgr.generate_models("inv_model", model_set_id="tight", shading={"max_surfaces": 1, "radius_m": 200})
    tight = mgr.model_manifest("inv_model", "tight")
    assert out["shading"]["settings"]["max_surfaces"] == 1 and "rule" not in out["shading"]
    assert all(m["shading_surfaces"] == 1 for m in tight["models"])
    assert out["shading"]["buildings_with_surfaces_left_out"] == len(tight["models"])
    assert any("farther walls are left out" in w for w in out["warnings"])
    assert any("edge of the stock" in w for w in out["warnings"])
    assert any("estimated" in w for w in out["warnings"])

    mgr.generate_scenario("inv_model", "tight", {"name": "led", "measures": [{"type": "lighting", "reduction": 0.4}]})
    assert mgr.model_manifest("inv_model", "tight__led")["shading"]["settings"] == tight["shading"]["settings"]

    off = mgr.generate_models("inv_model", model_set_id="unshaded", shading={"enabled": False})
    assert off["shading"]["surfaces_used"] == 0 and any("shading is off" in w for w in off["warnings"])
    with pytest.raises(ValueError, match="Unknown shading setting"):
        mgr.generate_models("inv_model", model_set_id="bad", shading={"radius": 5})
    assert not (mgr.stock_dir("inv_model") / "models" / "bad").exists()

    rerun = mgr.rerun_record(mgr.project_record("inv_model")["record_path"])
    assert rerun["reproduced"] is True, rerun["warnings"]
    assert {m["model_set_id"] for m in rerun["model_sets"]} >= {"tight", "tight__led", "unshaded"}


def _fake_results(mgr, stock_id, set_id, total=1000.0, row="h1,100.0"):
    d = mgr.stock_dir(stock_id) / "models" / set_id / "results" / "latest"
    d.mkdir(parents=True, exist_ok=True)
    (d / "summary.json").write_text(json.dumps({
        "created_at": record.now(), "coverage": {"buildings_with_results": 1},
        "district": {"total_kwh": total, "by_fuel_kwh": {"electricity": total},
                     "peak_kw": {"electricity": {"kw": 3.0, "month": 7, "day": 1, "hour": 16}}}}))
    (d / "buildings.csv").write_text("building_id,total_kwh\n" + row + "\n")
    (d / "district_hourly.csv").write_text("hour_of_year,electricity_kw\n1,3.0\n")


@needs_idd
def test_compare_with_checks_models_and_results(tmp_path):
    mgr = _project(tmp_path)
    path = mgr.project_record("inv_model")["record_path"]
    mgr.rerun_record(path)

    out = mgr.project_record("inv_model_rerun", compare_with=path)
    c = out["comparison"]
    assert c["models_reproduced"] is True and c["results_reproduced"] is None
    assert c["inputs_changed"] == [] and c["weather_identical"] is True and c["software_differences"] == []
    assert any("results were not compared" in w for w in out["warnings"])
    assert (mgr.stock_dir("inv_model_rerun") / "record_comparison.json").is_file()

    _fake_results(mgr, "inv_model", "baseline")
    _fake_results(mgr, "inv_model_rerun", "baseline")
    path = mgr.project_record("inv_model")["record_path"]
    c = mgr.project_record("inv_model_rerun", compare_with=path)["comparison"]
    res = [m["results"] for m in c["model_sets"] if m["model_set_id"] == "baseline"][0]
    assert c["results_reproduced"] is True and res["district_identical"] is True
    assert res["per_building_results_identical"] is True and res["hourly_profiles_identical"] is True
    assert res["largest_relative_difference"] == 0.0

    _fake_results(mgr, "inv_model_rerun", "baseline", total=1010.0, row="h1,101.0")
    out = mgr.project_record("inv_model_rerun", compare_with=path)
    res = [m["results"] for m in out["comparison"]["model_sets"] if m["model_set_id"] == "baseline"][0]
    assert out["comparison"]["results_reproduced"] is False and res["per_building_results_identical"] is False
    assert res["largest_relative_difference"] == pytest.approx(0.01)
    assert res["largest_difference_in"] in ("total_kwh", "by_fuel_kwh.electricity")
    assert any("results differ" in w for w in out["warnings"])

    with pytest.raises(FileNotFoundError):
        mgr.project_record("inv_model_rerun", compare_with=str(tmp_path / "nope.json"))


def test_compare_results_without_table_hashes_falls_back_to_district_numbers():
    old = {"results_id": "latest", "district": {"total_kwh": 10.0, "by_fuel_kwh": {"electricity": 10.0}}}
    new = {"results_id": "latest", "district": {"total_kwh": 10.0, "by_fuel_kwh": {"electricity": 10.0}}}
    out = record.compare_results(old, new)
    assert out["district_identical"] is True and out["per_building_results_identical"] is None
    new["district"]["by_fuel_kwh"]["natural_gas"] = 1.0  # a number the record does not have
    out = record.compare_results(old, new)
    assert out["district_identical"] is False and out["largest_relative_difference"] is None


@needs_idd
def test_models_are_the_same_after_a_restart(tmp_path):
    """A stock reloaded from disk must give the models it gave in the session that loaded it."""
    from .test_urban_stock import fc, feature, rect

    (tmp_path / "blocks.geojson").write_text(json.dumps(fc(
        # floors and a height that centimetre rounding would change (40 ft)
        feature(rect(0, 0, 30, 20), building="office", id="a", **{"building:levels": "3", "height": "12.192"}),
        # height only: the floor count is inferred from it
        feature(rect(40, 0, 30, 20), building="office", id="b", height="10"),
        # height only and implausibly low: kept as given on the first load
        feature(rect(0, 30, 12, 10), building="house", id="c", height="1"),
    )))
    mgr = _manager(tmp_path)
    mgr.load_from_file(str(tmp_path / "blocks.geojson"), stock_id="s")
    mgr.resolve_weather("s", weather_file=EPW)
    mgr.generate_models("s", model_set_id="in_session")
    first = {b.building_id: (b.num_floors, b.floor_to_floor_m, b.height_m) for b in mgr.get("s").buildings}

    fresh = _manager(tmp_path)  # a new server process: the stock is read from disk
    again = {b.building_id: (b.num_floors, b.floor_to_floor_m, b.height_m) for b in fresh.get("s").buildings}
    assert again == first
    assert first["c"][2] == 1.0 and first["a"][2] == 12.192
    fresh.generate_models("s", model_set_id="after_restart")
    a, b = fresh.model_manifest("s", "in_session"), fresh.model_manifest("s", "after_restart")
    assert a["models_sha256"] == b["models_sha256"]
