# Paper materials

Everything behind the numbers, tables and figures of the SoftwareX paper on UBEM-MCP, "UBEM-MCP: Urban building energy modeling data and simulation for AI assistants". The submitted paper used v1.0.0; the checks added in its revision (second table below) used v1.1.0, whose models are byte for byte the same with the default settings. All examples run through the UBEM-MCP Python library, which calls the same code as the MCP tools. Scripts live in `src/scripts/`; run them inside the dev container from `src/` (see the repository README).

## Figures

```bash
python paper/figures/make_figures.py      # needs matplotlib; writes fig*.png, fig*.pdf and graphical_abstract.* in paper/figures/
```

The script reads only the files in `results/`. Fig. 3 draws footprints from `src/agent_tests/fixtures/campus.geojson` (© OpenStreetMap contributors, ODbL).

## Where each result comes from

| Paper | What | Script and command | Result files in `results/` |
|---|---|---|---|
| Table 1 | Use cases in the UBEM literature | `literature/analyze_sample.py` (see below) | `literature/manual_codes.csv` |
| Table 2, Fig. 1 | Tool families | the server's tool list | `tool_counts.json` |
| Sec. 2.5, Fig. 2 | Archetypes against DOE reference results: Tucson (2B), San Francisco (3C), Baltimore (4A) | `validate_archetypes.py --epw <file> --climate-zone 2B --out <dir> --workers 4` | `archetypes_2B_tucson.json`, `archetypes_3C_san_francisco.json`, `archetypes_4A_baltimore.json` |
| Sec. 2.5 | Batch throughput: 1, 2 and 4 workers on a random 24-building subset of a 1,961-building neighbourhood | `benchmark_scaling.py --geojson <neighbourhood> --weather-file <Tucson TMYx> --climate-zone 2B --sizes 24 --workers 1 2 4` | `batch_scaling_workers.json` |
| Sec. 3.1, Table 4, Fig. 3 | Campus electrification (U1, U2) | `run_case_study.py --geojson agent_tests/fixtures/campus.geojson --default-year 1960 --out <dir> --workers 4` | `campus_electrification.json`, `campus_buildings_comparison.csv`, `campus_district_hourly_baseline.csv`, `campus_district_hourly_electrified.csv` |
| Sec. 3.1 | Reproduction by an AI assistant (task `S41_campus`) and short agent tasks | `agent_tests/harness/claude_code.py S41_campus --max-turns 300 --timeout 18000`; short tasks: `claude_code.py U1_district U2_retrofit U3_data U3_resstock U4_validate --repeat 3`; then `agent_tests/summarize.py --since 20261025` (see `agent_tests/README.md`) | `agent_runs.json` |
| Sec. 3.1, 3.3 | Models regenerated from project records and compared with the simulated ones | `verify_examples.py` | `verify_examples.json` |
| Sec. 3.2 | Data-only inventory (U3): OpenStreetMap, Pima County parcels, ComStock/ResStock | `run_data_example.py` | `data_only_inventory.json` |
| Sec. 3.3, Table 5, Fig. 4 | Seattle benchmarking comparison (U4), with step 6 (heating fuel from the meters) | `run_measured_example.py --out <dir> --workers 4`, then `--compare-only --fuel-step` | `seattle_measured.json`, `seattle_meters_archetype_fuel.csv`, `seattle_meters_fuel_from_data.csv` |

## Checks added in the revision (v1.1.0)

The Supplementary Material of the paper describes each check; section numbers refer to it.

| Paper | What | Script and command | Result files in `results/` |
|---|---|---|---|
| Sec. 2.2, 3.1; Suppl. S2 | Neighbor shading: default settings on the campus and Seattle stocks, and the campus baseline and 12 Seattle buildings rerun with no shading, no limits and a 150 m radius | `run_shading_sensitivity.py --workspace <output dir> --stock-id <stock> --reference <simulated model set> --out <file> [--sample 12 --only-limited]` | `shading_campus_default.json`, `shading_campus.json`, `shading_seattle_default.json`, `shading_seattle.json` |
| Sec. 3.1; Suppl. S3 | 28 buildings of the campus district in URBANopt 1.3.0, and the comparison by building type | `urbanopt/README.md` (Dockerfile, feature-file and result scripts), then `urbanopt/compare.py` | `../urbanopt/urbanopt_campus_results.csv` (and the files next to it), `urbanopt_comparison.json` |
| Sec. 2.5; Suppl. S4 | Archetype check with the references' own weather files (Phoenix, Chicago) and with Tucson TMY3; the DOE reference models themselves in EnergyPlus 26.1 | `validate_archetypes.py --epw <file> --climate-zone <zone> --out <dir>`; `run_reference_models.py --out <dir> --archetypes <5A validation.json>` | `archetypes_2B_phoenix_tmy3.json`, `archetypes_2B_tucson_tmy3.json`, `archetypes_5A_chicago.json`, `reference_models_5A.json` |
| Sec. 2.5; Suppl. S5 | Simulation time by archetype for the campus and Seattle batches | `runtime_by_archetype.py --workspace <output dir> --stock-id <stock> --model-set-id <set>` | `runtime_campus.json`, `runtime_seattle.json` |
| Sec. 3.1, Table 5; Suppl. S6 | Campus study with year built 1990 and 2010 and with university buildings as medium offices | `run_sensitivity.py --geojson agent_tests/fixtures/campus.geojson --reference-year 1960 --out <dir> --cases year:1990 year:2010 archetype:secondary_school=medium_office` | `campus_sensitivity.json` |
| Sec. 3.1; Suppl. S7 | Task `U1_district` by the same model without UBEM-MCP (a shell with Python and EnergyPlus), three runs | `agent_tests/harness/claude_code_baseline.py U1_district --model claude-opus-5-5 --repeat 3 --host-dir <dir>` (see the note in the result file on how the three runs were started) | `agent_baseline.json`, `agent_baseline_answers/` |
| Sec. 3.3; Suppl. S8 | Seattle: degree days of 2019 against the typical-year files; error by archetype and vintage | `weather_year_check.py --epw <models' EPW> --isd-csv <NOAA ISD hourly CSV> --station-epw <airport EPW> --year 2019`; `compare_to_measured` (v1.1.0) on the example's outputs | `seattle_weather_year.json`, `seattle_by_archetype_and_vintage.json` |
| Sec. 3.1, 4; Suppl. S9 | Campus study rerun from its October 2026 project record, simulated and compared with the recorded results | `verify_examples.py <output dir>:case_study --simulate --keep-record --workers 4` | `verify_campus_rerun.json` |

The NOAA observations are public domain and are downloaded with the URL given in `weather_year_check.py`. URBANopt is NREL's (BSD-style license); its project files here were written for this comparison.

Data sources and licences: OpenStreetMap (ODbL 1.0), Climate.OneBuilding.Org weather (downloaded at run time, not redistributed), Pima County parcels (requested fields: parcel number and land-use code only), City of Seattle building energy benchmarking (public domain), NREL ComStock/ResStock (CC BY 4.0), DOE Commercial Reference Buildings and residential prototypes (CC BY 4.0).

OpenStreetMap and the county and city data change over time; the data-only and Seattle examples record the fetch date (17 October 2026) and keep the raw responses with their outputs, so a new fetch can give slightly different counts.

## Literature evidence for the use cases (Table 1)

`literature/` reproduces the corpus analysis behind Table 1.

| File | What it is |
|---|---|
| `fetch_openalex.py` | Searches OpenAlex titles and abstracts with 13 UBEM queries and writes `works.jsonl` (1,005 records on 2026-10-17). Set `OPENALEX_MAILTO` to use OpenAlex's polite pool. |
| `classify.py` | Keyword rules that tag each on-topic paper with an abstract (600 papers) with one or more categories; writes `coded.json` and `coded.csv`. |
| `records.csv` | Identifier, DOI, year, type, citations, venue and title of every record. Abstracts are left out because they may be under publishers' copyright; fetch them again with `fetch_openalex.py`. |
| `keyword_codes.csv` | The keyword categories of the 600 papers. |
| `sample_ids.json`, `manual_codes.csv` | The random sample of 120 papers and the main contribution one author coded for each (118 on topic). |
| `codebook.md` | The codes and how to apply them. |
| `analyze_sample.py` | Shares with Wilson 95% intervals; with a second coder's sheet, agreement and Cohen's kappa. |
| `make_tables.py` | Builds the committed tables from a fetch, and a blind sheet for a second coder. |

```bash
cd paper/literature
python analyze_sample.py                      # Table 1, column 2
python fetch_openalex.py works.jsonl          # a new fetch (results change as OpenAlex grows)
python make_tables.py --second-coder works.jsonl 30 sheet.csv
```

OpenAlex metadata are CC0.
