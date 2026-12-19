# Changelog

## 1.1.0 (2026-12-18)

Changes made while revising the SoftwareX paper in response to its reviewers (see [paper/](paper/README.md) for the new result files). Models generated with the default settings are byte-for-byte the same as those of 1.0.0, and the tool count is unchanged (68).

- **Neighbor shading is a setting, and what it leaves out is reported.** `generate_building_models` and `simulate_building_stock` take `shading` (`enabled`, `radius_m`, `max_neighbors`, `max_surfaces`, `min_edge_m`; defaults 60 m, 20 buildings, 60 surfaces, 2 m, as fixed in 1.0.0; `null` removes a limit). The model set's manifest records the settings, the selection rule and, per building, the neighbors and surfaces found, used and left out, how many neighbor heights are estimates and whether the building is near the edge of the stock. The tools' answers summarize this and warn in plain language. A retrofit scenario uses its baseline's settings, and a project record stores them and applies them at rerun.
- **A rerun can be checked on its results, not only its models.** `export_project_record` takes `compare_with`, another record of the same study: it compares software and package versions, input and weather file hashes, every model set, every district number and the per-building and hourly result tables. Result entries of a record now hold the hashes of those tables. `scripts/verify_examples.py --simulate` reruns an example from its record, simulates it and reports the comparison.
- **Weather files that are no longer on disk.** `rerun_project_record` downloads the recorded Climate.OneBuilding.Org station and dataset again and warns when the file served now is not the recorded one. Records store the station.
- **The archetype library's hash no longer depends on line endings.** A checkout on Windows that converted line endings made a record report the library as changed although its content was the same. Records now also hold a hash of the content, old records are compared file by file with either kind of line ending, and `.gitattributes` keeps text files with LF on every platform.
- **A stock reads back from disk exactly as it was loaded.** Reloading a saved stock (for example after a server restart) reapplied the height check to buildings whose floor count had been inferred from a given height, and read heights rounded to centimetres. A model generated after a restart could therefore differ from one generated in the session that loaded the stock: in the Seattle example, one neighbor's shading height for one of 144 buildings. The reload now keeps what the first load made, heights are saved in full when rounding would change them, and a test generates the same models before and after a restart.
- **Measured comparison by vintage.** `compare_to_measured` also reports the median error by archetype and vintage, with measured and modeled EUI, so a gap can be traced to an age class's assumed envelope and systems.
- **New scripts** behind the revised paper: `run_sensitivity.py` (assumed year built and archetype), `run_shading_sensitivity.py`, `run_reference_models.py` (the DOE reference models themselves in the installed EnergyPlus), `runtime_by_archetype.py`, `weather_year_check.py` (degree days of a measured year against a typical-year file), and, for the agent tests, `harness/claude_code_baseline.py` with `harness/shell_server.py` (the same client and model with a general shell instead of UBEM-MCP).

## 1.0.0 (2026-10-26)

First release, described in the SoftwareX paper (see [paper/](paper/README.md)). Built on EnergyPlus-MCP v0.1.0, whose 35 single-model tools are kept.

New in UBEM-MCP:

- **Building stocks**: load GeoJSON or fetch OpenStreetMap footprints; model mode (archetype per building) or data mode (raw inventory, unknown values left empty); join parcels, points or other GIS layers; query, group and export (CSV, GeoJSON, ComStock-style columns) with sources and licences; personal columns dropped on load and refused in joins.
- **Site weather**: nearest Climate.OneBuilding.Org station, typical-year weather and ASHRAE 169 climate zone.
- **Archetype models**: EnergyPlus models generated per building from the DOE Commercial Reference Buildings and the residential single-family prototype, with every assumption listed; building data (such as heating fuel) override archetype defaults; users' own EnergyPlus models can replace archetypes, and models for older EnergyPlus versions are upgraded.
- **Background batches**: any set of EnergyPlus models as a job with progress, time left, failures grouped by cause, cancellation and restart-safe records; one batch at a time with a worker cap; long-poll waiting.
- **District results and retrofit scenarios**: totals, end uses by fuel, hourly peaks, per-building EUI and maps; declarative measure lists compared with their baseline.
- **Measured data**: bills, meters or benchmarking tables matched to buildings and compared with models using ASHRAE Guideline 14 statistics, by fuel and archetype.
- **ComStock and ResStock**: county-level reference data, weighted queries and benchmarks.
- **Project records**: input hashes, software versions and recipes; one tool reruns a study and checks that its models match.
- **One envelope on every new tool** (`ok`, `warnings`, `error_type`, `error`) as MCP structured content, on the 33 tools added in UBEM-MCP; workflow guides as MCP prompts, resources and a plain tool.
- **Three entry points**: MCP server (stdio or authenticated streamable HTTP), Python library (`UBEM` class) and `ubem-mcp` command line.
- **Ready-to-run image** `ghcr.io/tensorbuildlab/ubem-mcp` with EnergyPlus 26.1, built and tested by `.github/workflows/image.yml` and published with each release.
- **Tests**: unit tests on Python 3.10–3.12, integration tests with real EnergyPlus 26.1 in CI, and agent tasks with two harnesses (Claude Code and a generic MCP client).

Fixed before release:

- Repository layout follows the SoftwareX requirements: the source code is under `src/` (formerly `ubem-mcp-server/`), and the license files are `LICENSE.txt` (UBEM-MCP) and `LICENSE-EnergyPlus-MCP.txt` / `COPYRIGHT-EnergyPlus-MCP.txt` (code carried over from EnergyPlus-MCP).
- `paper/figures/make_figures.py` reads the current result file names, embeds fonts as TrueType, and also draws the graphical abstract.
- Batch workers are threads that each start an EnergyPlus process, instead of forkserver worker processes, which re-imported the caller's main script: an unguarded script ran again in every worker and code read from stdin failed in every worker.
- `aggregate_stock_results` answers `ok: false` when no building has results, and warns when only some do.
- `cancel_batch` stops EnergyPlus runs in progress; a server that stops (for example when its MCP client disconnects) stops its unfinished batches and records them as cancelled, and a batch record left 'running' by a stopped server reads as cancelled.
- The server and library start without EnergyPlus (single-model tools report the missing installation when called); outside the container the workspace defaults to the current folder and EnergyPlus 26.1 is found in its default install folder.
