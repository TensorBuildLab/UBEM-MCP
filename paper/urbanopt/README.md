# URBANopt model of the UBEM-MCP campus district (Tucson, AZ)

Purpose: model the same district that was modelled with UBEM-MCP (106 buildings,
`input/ubem_mcp_campus_stock.geojson`) with NREL's URBANopt, using its standard baseline
workflow, and report per-building annual energy. Nothing was tuned towards the UBEM-MCP
numbers. This file is the record of what was done. All times are UTC, 18 Dec 2026.

## 0. Note on how the run ended

The Docker engine stopped (the host disk was nearly full) while the main scenario was being
post-processed with `uo process --default`. No simulation was affected: all runs had finished.
The per-building results in this folder were read from each building's own URBANopt report and
EnergyPlus output (section 9), not from the scenario-level report, which was never written.
After the engine was restarted, the default feature reports (JSON) were copied out of the
project volume and the volume, container and image were removed to free disk space; the
reports are kept with the revision's working files, not in this repository. `finalize.sh` was
written for the collection step and was not executed.

## 1. What was run (short version)

| Run | Buildings | Mapper | Result files |
|---|---|---|---|
| Pilot | 9 requested: 1 per archetype (7) + 2 stress tests | standard `BaselineMapper` | `pilot/` |
| Residential pilot | 3 houses (median, largest, smallest) | standard | `pilot/*_residential_pilot.csv` |
| **Main run** | **29 (stratified subset): 28 finished, 1 failed** | standard | `urbanopt_campus_results.csv`, `urbanopt_campus_end_uses.csv`, `urbanopt_campus_summary_by_archetype.csv` |
| Supplementary A | hotel as SmallHotel, 3 quick-service restaurants as QuickServiceRestaurant | non-standard subclass of the mapper | `supplementary/*_prototype_variant.csv` |
| Supplementary B | the 10 subset houses without a residential template | standard | `supplementary/*_res_no_template.csv` |
| Supplementary C | the one building that failed in the main run, with its 1.61 m footprint edge removed | standard | `supplementary/*_short_edge_fix.csv` |

Option chosen for the main run: **stratified subset** (option 3 of the task), because the
pilot showed that neither all 106 buildings nor the 40 non-residential buildings can finish
in 2.5 h with 2 parallel processes (section 7). The other 77 buildings (21 schools, 56
houses) were not simulated. A scenario file that adds the 56 remaining houses was prepared
(`project_inputs/baseline_scenario_subset29_plus_56houses.csv`) but not run, to stay within
the time limit.

## 2. Versions

| Component | Version | Source |
|---|---|---|
| Base image | `nrel/openstudio:3.10.0` (digest `sha256:ca8c428d499ce0345742e90a86a701a4c779bea450cb23f14e7023017f0942b7`, Ubuntu 24.04) | Docker Hub, `nrel` organisation |
| OpenStudio | 3.10.0+86d7e215a1 | base image |
| EnergyPlus | 25.1.0-1c11a3d85f | bundled with OpenStudio 3.10.0 |
| Ruby / Bundler | 3.2.2 / 2.4.10 | base image |
| URBANopt CLI | 1.3.0 (`gem install urbanopt-cli -v 1.3.0`) | rubygems.org |
| urbanopt-geojson / -scenario / -reporting / -core | 1.2.0 / 1.2.1 / 1.2.0 / 1.2.0 | rubygems.org (dependencies of the CLI and of the project Gemfile) |
| openstudio-standards | 0.8.2 | project `Gemfile.lock`; also printed by the measures ("Using OpenStudio Standards version 0.8.2") |
| openstudio-model-articulation / -common-measures / -extension | 0.12.2 / 0.12.3 / 0.9.7 | project `Gemfile.lock` |
| OpenStudio-HPXML (residential) | files shipped with URBANopt CLI 1.3.0 in `resources/residential-measures`; `HPXMLtoOpenStudio/resources/version.rb` says `OS_HPXML_Version = '1.11.0'`, HPXML schema 4.2 (the URBANopt compatibility matrix lists OpenStudio-HPXML 1.10.0 / ResStock v3.4.0 for CLI 1.1.0–1.3.0) | bundled with the CLI gem |

Version pairing was taken from the URBANopt compatibility matrix
(https://docs.urbanopt.net/developer_resources/compatibility_matrix.html: CLI 1.1.0–1.3.0 ↔
OpenStudio 3.10.0, Ruby 3.2.2) and the manual Linux install route
(https://docs.urbanopt.net/installation/linux.html). CLI 1.3.0 is the latest stable release;
1.4.0.rc1 (OpenStudio 3.11.0) is a release candidate without the residential workflow.
The full resolved gem list is in `project_inputs/Gemfile.lock`.

## 3. Files in this folder

| Path | Content |
|---|---|
| `Dockerfile` | image definition (`urbanopt-cli:1.3.0-os3.10.0`) |
| `make_feature_file.py` | builds the URBANopt feature file from the UBEM-MCP stock file |
| `collect_results.py` | reads the URBANopt feature reports and the EnergyPlus SQL files, writes the result CSVs |
| `run_all.sh`, `run_all_part2.sh`, `run_all_part3.sh` | the `uo run` / `uo process` commands that were executed (see the end of section 4) |
| `finalize.sh` | collection commands for all runs, including the copy of the URBANopt reports. **Not executed** (section 0) |
| `project_inputs/campus_feature_file.json` | the feature file used for the main run (106 buildings + site origin) |
| `project_inputs/building_mapping.csv` | per building: UBEM-MCP inputs → URBANopt inputs |
| `project_inputs/baseline_scenario_subset29.csv` | scenario file of the main run (which features were simulated, in which order); `baseline_scenario_all106.csv` lists all 106 features, `baseline_scenario_subset29_plus_56houses.csv` was prepared but not run |
| `project_inputs/subset_ids.txt`, `pilot_ids.txt`, `extension_house_ids.txt` | URBANopt feature ids of the stratified subset, of the pilot, and of the 56 houses that were not run |
| `project_inputs/Baseline.rb`, `base_workflow.osw`, `residential_mapper/`, `Gemfile`, `Gemfile.lock`, `runner.conf` | unmodified copies of the project files created by `uo create` (kept for the record) |
| `urbanopt_campus_results.csv` | **main result**: one row per simulated building |
| `urbanopt_campus_end_uses.csv` | annual end uses by fuel, one row per building and fuel |
| `urbanopt_campus_summary_by_archetype.csv` | sums per archetype over the finished buildings, URBANopt next to UBEM-MCP for the same building ids |
| `urbanopt_reports/` | not in this repository (section 0). It holds the default feature report of every main-run building. The copied reports of the supplementary runs are in `supplementary/reports_*/`. Note that in URBANopt's time-series CSVs electricity is in kWh but the gas columns are in kBtu; these CSVs were not used for the result files |
| `pilot/` | pilot results, pilot inputs (`project_inputs_v1/`: the first feature file, in which the houses still had string ids) |
| `supplementary/` | inputs, results and copied URBANopt reports of the three supplementary runs |
| `logs/` | Docker build log, `uo run` / `uo process` logs, `run_all.log` (step time stamps) |

The URBANopt project itself (≈0.5 GB of measures plus the EnergyPlus outputs) is in the
Docker volume `urbanopt_campus_proj` (mounted at `/uo` in the container `urbanopt-campus`):
`/uo/campus` (main project) and `/uo/respilot` (residential pilot and supplementary runs).

## 4. How to repeat

Host: Windows 11, Docker Desktop, Git Bash. Nothing is installed on the host.

```bash
cd paper/urbanopt
export MSYS_NO_PATHCONV=1

# image
docker pull nrel/openstudio:3.10.0
docker build -t urbanopt-cli:1.3.0-os3.10.0 -f Dockerfile .

# working container: project in a named volume (/uo), this folder mounted at /work,
# limited to 2 CPUs
docker volume create urbanopt_campus_proj
docker run -d --name urbanopt-campus --cpus 2 -v urbanopt_campus_proj:/uo \
  -v "<absolute path of paper/urbanopt>:/work" \
  urbanopt-cli:1.3.0-os3.10.0 sleep infinity
docker exec -it urbanopt-campus bash
```

Inside the container (always call `uo` from `/uo`, not from inside the project folder: inside
the project folder the CLI picks up the project `Gemfile` and stops with
`Could not find gem 'openstudio-common-measures'`):

```bash
cd /uo
# standard combined residential + commercial example project
uo create --project-folder campus --combined

# feature file from the UBEM-MCP stock, Tucson weather
python3 /work/make_feature_file.py --stock /work/input/ubem_mcp_campus_stock.geojson \
        --out-dir /work/project_inputs
cp /work/project_inputs/campus_feature_file.json /uo/campus/
cp /work/input/weather/USA_AZ_Tucson.722740_TMYx.2011-2025.* /uo/campus/weather/

# scenario files (one per mapper; only baseline_scenario.csv is used).
uo create --scenario-file /uo/campus/campus_feature_file.json
# -> /uo/campus/baseline_scenario.csv lists all 106 features with
#    URBANopt::Scenario::BaselineMapper (copy: project_inputs/baseline_scenario_all106.csv).
#    For the main run it was replaced by the 29-row file of the stratified subset
#    (same format; a row = one feature to simulate).
cp /work/project_inputs/baseline_scenario_subset29.csv /uo/campus/baseline_scenario.csv

# simulate (runner.conf: num_parallel = 2, the `uo create` default) and post-process
uo run     --feature /uo/campus/campus_feature_file.json --scenario /uo/campus/baseline_scenario.csv
uo process --default --feature /uo/campus/campus_feature_file.json --scenario /uo/campus/baseline_scenario.csv

# collect
python3 /work/collect_results.py --run-dir /uo/campus/run/baseline_scenario \
        --mapping /work/project_inputs/building_mapping.csv \
        --ubem /work/input/ubem_mcp_campus_results.csv \
        --subset-ids /work/project_inputs/subset_ids.txt \
        --summary /work/urbanopt_campus_summary_by_archetype.csv \
        --out-dir /work --copy-reports /work/urbanopt_reports
```

What was actually executed: `run_all.sh` started the main run (step 1); its later steps
were taken over by `run_all_part2.sh` (which started supplementary run A) and then by
`run_all_part3.sh` (post-processing of A, supplementary runs C and B, post-processing of the
main run). The wrapper scripts were replaced twice while a `uo run` was in progress, to add
run C, to drop the extension to the remaining houses and to use the free second process
slot; no simulation was interrupted by this. `logs/run_all.log` has the time stamps,
`finalize.sh` the collection commands for all runs (not executed; the CSVs in this folder
were written by the same `collect_results.py` calls issued one by one, the main-run call
without `--copy-reports`). The supplementary runs are described in section 8.

## 5. Feature file: what was taken from UBEM-MCP and how it was mapped

Taken from UBEM-MCP without change: footprint polygon (WGS84), number of stories, gross floor
area and footprint area (m² × 10.7639104 → ft², the unit of the URBANopt schema).

Project-level properties: `weather_filename = USA_AZ_Tucson.722740_TMYx.2011-2025.epw`
(the .epw/.ddy/.stat files of `input/weather`, md5 of the EPW identical to the input),
`climate_zone = 2B`, `default_template = DOE Ref Pre-1980`, `timesteps_per_hour = 1`,
`begin_date/end_date = 2017-01-01 / 2017-12-31` (the last two as in the URBANopt example
feature file; full-year simulation, 8760 h).

| UBEM-MCP archetype (n) | URBANopt `building_type` | Prototype chosen by the standard mapper (`Baseline.rb`, `lookup_building_type`) | `template` |
|---|---|---|---|
| single_family (66) | `Single-Family Detached` | OpenStudio-HPXML single-family detached (not openstudio-standards) | `Residential IECC 2006 - Customizable Template Sep 2020` |
| secondary_school (31) | `Education` | `SecondarySchool` | `DOE Ref Pre-1980` |
| full_service_restaurant (3) | `Food service` | `FullServiceRestaurant` | `DOE Ref Pre-1980` |
| quick_service_restaurant (3) | `Food service` | **`FullServiceRestaurant`** (URBANopt has no quick-service type) | `DOE Ref Pre-1980` |
| small_hotel (1, 4 stories) | `Lodging` | **`LargeHotel`** (mapper rule: more than 3 stories → LargeHotel) | `DOE Ref Pre-1980` |
| medium_office (1, footprint 66,691 ft²) | `Office` | `MediumOffice` (20,000–100,000 ft² footprint) | `DOE Ref Pre-1980` |
| small_office (1, footprint 17,822 ft²) | `Office` | `SmallOffice` (< 20,000 ft² footprint) | `DOE Ref Pre-1980` |

How the template is picked (URBANopt CLI 1.3.0, checked in the code and in every `in.osw`):

* Commercial: the mapper requires a `template` property (feature property, or the project
  `default_template`, which the GeoJSON gem copies into features that have none) and passes
  it unchanged to `create_bar_from_building_type_ratios` and
  `create_typical_building_from_model`. `year_built` is **not** used for commercial
  buildings: `Baseline.rb` has a `lookup_template_by_year_built` branch, but it is never
  reached because `Building#to_hash` of urbanopt-geojson 1.2.0 does not export `year_built`.
  `year_built = 1960` is in the feature file for information only. Every commercial `in.osw`
  has `template = DOE Ref Pre-1980` (column `template_in_osw` of the result file).
* Residential: the URBANopt schema only offers IECC templates (2006, 2009, 2012, 2015,
  2018). The oldest, IECC 2006, was used, plus `year_built = 1960`. With a template, the
  mapper fills envelope, HVAC efficiency and appliance arguments from
  `mappers/residential/template/iecc/*.tsv`; `year_built` is written to the HPXML file but
  has no effect then (OpenStudio-HPXML only uses it to default the air leakage when none
  is given). There is no pre-1980 residential vintage in the standard URBANopt workflow
  (other than sampling ResStock via a buildstock CSV, which was not used).

Required URBANopt inputs for which UBEM-MCP has no value (these are our assumptions, not
URBANopt defaults; the mapper stops without them): houses get `number_of_bedrooms = 3`,
`foundation_type = slab`, `attic_type = attic - vented`,
`number_of_stories_above_ground = number_of_stories`.

Not set, so URBANopt defaults apply: `system_type` (HVAC), `heating_system_fuel_type`,
`maximum_roof_height`, `window_to_wall_ratio`, schedules, emissions, everything else.

Feature ids: commercial features use the UBEM-MCP building id. Residential features use the
numeric part of the id (`way_872397693` → `872397693`), because the `BuildResidentialModel`
measure declares `urbanopt_feature_id` as an Integer argument; the UBEM-MCP id is the
feature `name`. `building_mapping.csv` has both ids; the result CSVs are keyed by the
UBEM-MCP id.

## 6. What the standard workflow did with these inputs (read from the run files)

Commercial buildings (openstudio-standards 0.8.2, measures of `base_workflow.osw`):

* Geometry: the footprint polygon is extruded (`urban_geometry_creation_zoning`), with a
  fixed floor-to-floor height of 3.6 m (UBEM-MCP: 3.05–4.0 m), 30 % window-to-wall ratio on
  every exterior wall (URBANopt default), and perimeter/core zoning derived from the
  polygon: on each story one perimeter zone per footprint edge (short edges included) plus
  core zone(s). Examples: 5 zones for a 4-edge restaurant, 26 for the 1-story small office
  and for the median 2-story school, 57 for the medium office, 404 for the 372-vertex Main
  Library. The columns `n_thermal_zones` and `min_zone_floor_area_m2` of the result file
  show this per building. Modelled floor area = polygon area × stories; it matches
  the UBEM-MCP gross floor area (column `floor_area_vs_input_pct`).
* Loads, schedules, constructions: DOE Ref Pre-1980 space types of the prototype, blended
  into one space type per story; constructions for ASHRAE 169-2013 zone 2B.
* HVAC: `system_type = Inferred`, i.e. openstudio-standards picks the system from building
  size and type (column `hvac_system_as_built`): PSZ-AC for small buildings (one per zone),
  PVAV with reheat for medium ones, VAV with reheat for large ones; natural-gas heating,
  electric cooling.
* Neighbours: the other 105 buildings of the feature file are added as shading surfaces
  (`surrounding_buildings = ShadingOnly`, the mapper default) when URBANopt finds that they
  can shade the building; their height is stories × 3 m.
* Weather / design days: Tucson TMYx EPW and DDY of `input/weather`, climate zone
  "ASHRAE 169-2013-2B".

Houses (OpenStudio-HPXML through `BuildResidentialModel`):

* Geometry is **not** the footprint polygon: a rectangular single-family detached unit with
  conditioned floor area = UBEM-MCP gross floor area, aspect ratio 2, 8 ft ceilings, slab,
  vented attic with gable roof, 18 % window-to-wall ratio (measure defaults). No neighbour
  shading.
* System: URBANopt's residential default `Residential - furnace and central air conditioner`
  with natural gas (gas furnace AFUE 0.80, central AC SEER 15, gas water heater EF 0.61, gas
  range and dryer); the IECC 2006 "Sep 2020" template also adds an energy recovery
  ventilator and ENERGY STAR-level appliances. Envelope from the template: wall assembly
  R-12.2, ceiling R-28.6, window U-0.65 / SHGC 0.40, 7 ACH50, ducts R-8.
* Climate zone for the template lookup: the mapper does not use the `climate_zone`
  property. It looks up the EPW's WMO number (722740) in OpenStudio-HPXML's
  `zipcode_weather_stations.csv` and takes the first matching row, which is Nogales, AZ,
  **IECC 3B** (Tucson is 2B). The only difference between the 2B and 3B rows that matters
  here (slab houses) is the window U-factor (0.65 instead of 0.75 Btu/h·ft²·°F).
* Occupancy schedules are stochastic (mapper default), 60-minute time step.

## 7. Pilot, timing and the choice of option

Pilot (start 20:03:46, standard mapper, 2 parallel processes, feature file
`pilot/project_inputs_v1/`):

| Building | Archetype | Result | Wall time of the datapoint |
|---|---|---|---|
| relation_129137 | medium_office (18,587 m², 57 zones) | finished | 12.8 min |
| relation_3311334 | small_office (1,656 m², 26 zones) | finished | 7.7 min |
| way_237187090 | small_hotel (5,689 m²) | finished | 10.9 min |
| way_237187095 | full_service_restaurant (193 m²) | finished | 3.3 min |
| way_244908252 | quick_service_restaurant (256 m²) | finished | 4.0 min |
| way_34228395 | secondary_school, median size (1,672 m², 26 zones) | finished | 13.8 min |
| way_32968917 | secondary_school, Main Library, 372-vertex footprint (stress test) | **stopped by us** after 20 min: 404 thermal zones, still in the first HVAC sizing run | – |
| way_872397693, way_113835570 | single_family (median, largest) | **failed** in 10 s: `Could not set argument 'urbanopt_feature_id' to value 'way_872397693': passed argument has type 'String' while 'Integer' was expected` | – |

Fix for the houses: integer feature ids (section 5). Residential pilot with the corrected
feature file (separate project copy `/uo/respilot`, 1 process): 3 houses finished in 93 s,
91 s and 62 s.

Estimate for 2 parallel processes: 31 schools × ≈14 min (median; larger ones more) ≈ 430
CPU-min, the other 9 commercial buildings ≈ 54 CPU-min, 66 houses × ≈1.5 min ≈ 100 CPU-min.
All 106 buildings ≈ 4.9 h, the 40 non-residential buildings ≈ 4.0 h; both are over the
2.5 h limit. Therefore the **stratified subset** was run: all 9 restaurant / hotel / office
buildings, 10 of the 31 schools (every 3rd when sorted by floor area: 111 … 5,935 m²) and
10 of the 66 houses (every 6th when sorted by floor area: 38 … 820 m²); ids in
`project_inputs/subset_ids.txt`.

Main run (`run_all.sh`, step 1): start 20:50:35, end 22:52:54, i.e. 122 min wall-clock
for the 23 subset buildings that were not already done in the pilot (22 finished, 1 failed),
2 parallel processes. From 22:20 on only the last and largest school of the subset was
still running; the second slot was used for the supplementary runs (section 8). Together
with the 6 reused pilot datapoints, the 29 datapoints of the subset add up to 262 minutes of
datapoint run time. Run time per datapoint (column `run_seconds`; the machine was shared with another
simulation job, so times vary):

| Archetype | n finished | min (min) | median (min) | max (min) | sum (min) |
|---|---|---|---|---|---|
| full_service_restaurant | 2 (+1 failed after 3.3) | 3.3 | – | 6.5 | 10 |
| quick_service_restaurant | 3 | 4.0 | 5.8 | 6.8 | 17 |
| small_office | 1 | 7.7 | 7.7 | 7.7 | 8 |
| small_hotel | 1 | 10.9 | 10.9 | 10.9 | 11 |
| medium_office | 1 | 12.8 | 12.8 | 12.8 | 13 |
| secondary_school | 10 | 7.0 | 14.6 | 37.8 | 182 |
| single_family | 10 | 1.4 | 1.8 | 2.5 | 19 |

The one failure of the main run: **way_399725111** (full_service_restaurant, 442.8 m²).
EnergyPlus stops on 10 April of the run period with
`Temperature (high) out of bounds [500.05] for zone="BUILDING STORY 1 THERMALZONE 2", for surface="SURFACE 14"`.
Cause: the footprint has a 1.61 m edge; URBANopt's zoning makes a perimeter zone with
0.02 m² floor area (5.8 m² of exterior wall) on it, and with the restaurant's internal gains
(497 W/m²) the heat balance of that zone diverges. Not fixed in the main run; see
supplementary run C.

Deviations from a single clean run, none of which changes a result:

1. The 6 commercial buildings that finished in the pilot were **not** simulated again. The
   final feature file differs from the pilot one only in the ids of the 66 residential
   features (checked: all other properties and all geometries identical). URBANopt would
   have re-run them because the feature file is newer than their `out.osw`; we prevented
   that with `touch run/baseline_scenario/<id>/out.osw` for those 6 datapoints.
2. The first start of the main run was stopped during input-file generation (before any
   simulation started) to change the order of the scenario file
   (`logs/main_run_aborted_before_start.log`).
3. The project was first created with `uo create --project-folder campus --combined --empty`.
   That variant leaves out `runner.conf`, `measures/` and `weather/`, so the project was
   created again with `uo create --project-folder campus --combined --overwrite`; the
   example feature file that comes with it is not used.
4. `uo process --default` of the main scenario was started by hand at 22:55 after the main
   run had ended. It did **not** complete: it died at 23:15:23 with a bus error when the
   Docker engine went down (section 0). The supplementary scenarios were post-processed
   normally.

## 8. Supplementary runs (not part of the main result)

All three were run in `/uo/respilot`, a copy of the main project (same mapper files, same gems).

**A. Prototype variant** (`supplementary/BaselinePrototypeOverride.rb`, a non-standard
subclass of the standard mapper copied into `mappers/`; scenario
`supplementary/prototype_variant_scenario.csv`). Only the prototype name handed to
openstudio-standards is changed: `Lodging` → `SmallHotel` for the hotel and `Food service` →
`QuickServiceRestaurant` for the 3 quick-service restaurants. Purpose: the standard URBANopt
mapper cannot select these prototypes for these buildings, UBEM-MCP used them.
Results: `supplementary/urbanopt_campus_results_prototype_variant.csv` (+ end uses).

**B. Houses without a residential template** (feature file
`supplementary/res_no_template_inputs/campus_feature_file_res_no_template.json`, made with
`make_feature_file.py --residential-template none`; scenario
`supplementary/res_no_template_scenario.csv`, the 10 subset houses). Without a template the
mapper leaves the envelope and equipment at the `BuildResidentialHPXML` defaults (wall
assembly R-11.9, ceiling R-31.6, windows U-0.37 / SHGC 0.30, gas furnace AFUE 0.78, AC
SEER 13, uninsulated ducts, no mechanical ventilation, standard appliances) and
OpenStudio-HPXML derives the air leakage from `year_built = 1960`.
Results: `supplementary/urbanopt_campus_results_res_no_template.csv` (+ end uses).

**C. The failed restaurant with a simplified footprint**
(`supplementary/make_short_edge_fix_feature_file.py`, feature file
`supplementary/short_edge_fix_inputs/campus_feature_file_short_edge_fix.json`, scenario
`supplementary/short_edge_fix_scenario.csv`). In the main run way_399725111
(full_service_restaurant, 442.8 m²) fails in EnergyPlus (section 7). Its footprint has five
edges of 27.9, 15.0, 29.1, 14.7 and 1.61 m; URBANopt's zoning makes a perimeter zone of
0.02 m² floor area on the 1.61 m edge. For this run the vertex at one end of that edge was
removed (5 → 4 vertices, footprint area −2.06 %); nothing else was changed.
Results: `supplementary/urbanopt_campus_results_short_edge_fix.csv` (+ end uses).

Supplementary results next to the main run and UBEM-MCP (kWh per year; EUI in kWh/m² on
the conditioned floor area of each model):

| Building | Run | Prototype | Electricity | Gas | Site energy | Floor area (m²) | EUI |
|---|---|---|---|---|---|---|---|
| way_244908251 (quick_service_restaurant) | main | FullServiceRestaurant | 299,586 | 150,508 | 450,092 | 330.4 | 1,362.4 |
| | suppl. A | QuickServiceRestaurant | 391,267 | 226,367 | 617,636 | 330.4 | 1,869.5 |
| | UBEM-MCP | quick_service_restaurant | 320,390 | 255,836 | 576,226 | – | 1,744.2 |
| way_244908252 (quick_service_restaurant) | main | FullServiceRestaurant | 270,253 | 115,942 | 386,194 | 255.5 | 1,511.4 |
| | suppl. A | QuickServiceRestaurant | 316,017 | 174,911 | 490,931 | 255.5 | 1,921.3 |
| | UBEM-MCP | quick_service_restaurant | 249,817 | 198,503 | 448,320 | – | 1,754.5 |
| way_399725109 (quick_service_restaurant) | main | FullServiceRestaurant | 179,900 | 84,303 | 264,203 | 184.4 | 1,432.6 |
| | suppl. A | QuickServiceRestaurant | 224,214 | 127,231 | 351,444 | 184.4 | 1,905.7 |
| | UBEM-MCP | quick_service_restaurant | 181,790 | 144,075 | 325,865 | – | 1,767.0 |
| way_237187090 (small_hotel) | main | LargeHotel | 1,548,719 | 569,333 | 2,118,053 | 5,689.4 | 372.3 |
| | suppl. A | SmallHotel, **not usable, see below** | 673,464 | 88,561 | 762,025 | 1,422.3 conditioned of 5,689.4 | (535.8) |
| | UBEM-MCP | small_hotel | 1,077,089 | 248,546 | 1,325,634 | – | 233.0 |
| way_399725111 (full_service_restaurant) | main | FullServiceRestaurant | failed | failed | failed | – | – |
| | suppl. C | FullServiceRestaurant, footprint −2.06 % | 381,775 | 195,236 | 577,011 | 433.7 | 1,330.3 |
| | UBEM-MCP | full_service_restaurant | 368,206 | 265,476 | 633,683 | – | 1,461.0 |

**The SmallHotel variant of the hotel is not a valid model.** With the SmallHotel prototype
the URBANopt workflow gave an HVAC system (PSZ-AC) to the ground story only; stories 2–4
(33 of 44 zones, 4,267 of 5,689 m²) are unconditioned. The log of
`create_typical_building_from_model` shows why: openstudio-standards 0.8.2 cannot look up
the blended guest-room space types (`Space type properties lookup failed:
{"template"=>"DOE Ref Pre-1980", "building_type"=>"SmallHotel", "space_type"=>"GuestRoom123Occ"}`),
so no system is assigned to the guest-room stories. Its numbers are listed only to document
this; they should not be compared with UBEM-MCP. The three QuickServiceRestaurant models and
the run C model are fully conditioned.

Supplementary run B, the 10 subset houses (kWh per year: electricity / gas / EUI in kWh/m²).
In run B the inputs written to the workflow were: no template, `year_built = 1960`, wall
R-11.9, ceiling R-31.6, windows U-0.37 / SHGC 0.30, furnace AFUE 0.78, AC SEER 13, water
heater EF 0.67, no mechanical ventilation, uninsulated ducts; OpenStudio-HPXML set the air
leakage to 9.3 ACH50 from the year built (7 ACH50 with the template).

| Building | Floor area (m²) | Main run (IECC 2006 template) | Suppl. B (no template) | UBEM-MCP |
|---|---|---|---|---|
| way_877699002 | 38.3 | 5,619 / 4,578 / 266.2 | 6,350 / 4,872 / 293.0 | 5,423 / 7,874 / 346.8 |
| way_34237675 | 110.2 | 8,386 / 5,275 / 124.0 | 9,811 / 5,800 / 141.7 | 12,227 / 16,049 / 256.6 |
| way_651079875 | 128.2 | 9,117 / 5,272 / 112.2 | 10,717 / 5,825 / 129.0 | 13,855 / 17,021 / 240.9 |
| way_34237835 | 164.2 | 10,417 / 5,494 / 96.9 | 12,097 / 6,153 / 111.1 | 16,737 / 20,462 / 226.5 |
| way_651786967 | 182.0 | 10,978 / 5,636 / 91.3 | 12,742 / 6,322 / 104.7 | 21,493 / 27,037 / 266.6 |
| way_729136064 | 218.3 | 12,250 / 5,800 / 82.7 | 14,250 / 6,525 / 95.2 | 21,617 / 25,474 / 215.7 |
| way_399725103 | 233.9 | 12,775 / 5,911 / 79.9 | 14,864 / 6,661 / 92.0 | 17,034 / 18,524 / 152.0 |
| way_872397734 | 291.5 | 14,656 / 6,178 / 71.5 | 17,017 / 6,914 / 82.1 | 28,963 / 32,619 / 211.3 |
| way_34228500 | 425.5 | 18,800 / 6,883 / 60.4 | 21,589 / 7,408 / 68.1 | 39,379 / 43,437 / 194.6 |
| way_34237645 | 819.5 | 30,714 / 8,475 / 47.8 | 34,211 / 7,306 / 50.7 | 75,461 / 85,073 / 195.9 |
| **Sum of 10** | 2,611.6 | 133,711 / 59,503 / 74.0 | 153,647 / 63,786 / 83.3 | 252,189 / 293,570 / 209.0 |

Run times of the supplementary runs: A 26 min (22:20:19–22:46:23, 1 process, while the last
school of the main run was still running), C 3 min, B 16 min (1 process). All supplementary
datapoints finished; report values equal the EnergyPlus tables (0.0 % difference).

## 9. How the numbers in the CSV files were extracted

`collect_results.py`, per datapoint directory `run/baseline_scenario/<feature id>/`:

* Energy: URBANopt default feature report. The collector prefers
  `feature_reports/default_feature_report.json` (the copy made by `uo process --default`)
  and otherwise reads `NNN_default_feature_reports/default_feature_reports.json`, the file
  the reporting measure writes at the end of each datapoint. The column `report_file` says
  which one was used for each row: for the **main run all 28 rows come from the reporting
  measure's file** (`025_default_feature_reports/...`), because `uo process` of the main
  scenario did not complete (section 0); the supplementary rows come from
  `feature_reports/`. In both cases: object `reporting_periods[0]`: `electricity_kwh`, `natural_gas_kwh`,
  `total_site_energy_kwh`, `site_EUI_kwh_per_m2`, and `end_uses.<fuel>_kwh.<end use>`. These
  fields are already in kWh; no conversion. `other_fuels_kwh` is the sum of the propane,
  fuel oil, other fuel and district fields (0 for every building).
* Floor area: `program.conditioned_area_sqft` × 0.09290304 → `urbanopt_floor_area_m2`
  (EnergyPlus "Net Conditioned Building Area"). `program.floor_area_sqft` × 0.09290304 →
  `urbanopt_total_building_area_m2` (EnergyPlus "Total Building Area"). For the commercial
  buildings both are the same. For the houses the total building area is twice the
  conditioned area because EnergyPlus counts the unconditioned attic; URBANopt's own
  `site_EUI_kwh_per_m2` uses the conditioned area, and so does `site_eui_kwh_m2` here.
  `site_eui_kwh_m2_on_input_area` divides by the UBEM-MCP gross floor area instead.
* HVAC: `hvac_system_requested` is the `system_type` argument in `in.osw` (`Inferred` for
  all commercial buildings); `hvac_system_as_built` is parsed from the openstudio-standards
  log line "System type is … for … building …" in `out.osw` (commercial) or from the
  `BuildResidentialModel` arguments in `in.osw` (houses); `idf_hvac_objects` counts the main
  HVAC objects in the simulated `in.idf`.
* `standards_building_type` and `template_in_osw`: arguments of
  `create_bar_from_building_type_ratios` in `in.osw`.
* Cross-check columns `sql_*`: read directly from the EnergyPlus output tables in
  `eplusout.sql` (`TabularDataWithStrings`, report `AnnualBuildingUtilityPerformanceSummary`:
  "Site and Source Energy / Total Site Energy / Total Energy", "End Uses / Total End Uses /
  Electricity | Natural Gas", "Building Area"), GJ × 277.7778 → kWh.
  `report_vs_sql_site_energy_pct` is the difference between the URBANopt report and the
  EnergyPlus table. `sql_unmet_occ_*_hr` are the EnergyPlus "Time Setpoint Not Met During
  Occupied Heating/Cooling" hours of the facility.
* `ubem_mcp_baseline_*`: copied from `input/ubem_mcp_campus_results.csv` for the same
  building id.
* `in_stratified_subset`: yes for the 29 buildings of the stratified subset.

Checks made: (1) units, by comparing the report values with the EnergyPlus tables for every
building (all 28 finished buildings: difference 0.0 %); (2) floor areas against the inputs (URBANopt floor area minus UBEM-MCP gross floor area: −0.84 % to +0.24 %, within ±0.05 % for 24 of the 28 buildings; total 50,057 vs 50,093 m²; all commercial zones are conditioned, i.e. conditioned area = total building area);
(3) one building by hand, medium office relation_129137: EnergyPlus table "Total Site
Energy" 13,396.61 GJ = 3,721,281 kWh, "Total End Uses" electricity 12,240.69 GJ =
3,400,192 kWh and natural gas 1,155.92 GJ = 321,089 kWh, total building area 18,587.34 m²,
720.74 MJ/m² = 200.2 kWh/m²; URBANopt report: 3,721,280.6 / 3,400,191.7 / 321,088.9 kWh,
200.205 kWh/m² (63.46 kBtu/ft²); (4) every simulated building ran 8760 h with the Tucson
TMYx file ("Tucson AZ USA SRC-TMYx WMO#=722740" in `eplusout.eio`).

## 10. Results

Main run, 28 finished buildings (file `urbanopt_campus_summary_by_archetype.csv`; the
UBEM-MCP columns are the sums of `input/ubem_mcp_campus_results.csv` over the same building
ids; URBANopt EUI = site energy / URBANopt floor area; the last column divides the UBEM-MCP
energy by the stock-file gross floor area):

| Archetype | n | Floor area (m²) | URBANopt electricity (kWh) | URBANopt gas (kWh) | URBANopt site energy (kWh) | URBANopt EUI (kWh/m²) | UBEM-MCP electricity (kWh) | UBEM-MCP gas (kWh) | UBEM-MCP site energy (kWh) | UBEM-MCP energy / stock GFA (kWh/m²) |
|---|---|---|---|---|---|---|---|---|---|---|
| full_service_restaurant | 2 of 3 | 360 | 356,606 | 164,131 | 520,733 | 1,446.7 | 306,118 | 224,297 | 530,415 | 1,473.4 |
| quick_service_restaurant (as FullServiceRestaurant) | 3 | 770 | 749,739 | 350,753 | 1,100,489 | 1,428.6 | 751,997 | 598,414 | 1,350,411 | 1,753.1 |
| small_hotel (as LargeHotel) | 1 | 5,689 | 1,548,719 | 569,333 | 2,118,053 | 372.3 | 1,077,089 | 248,546 | 1,325,634 | 233.0 |
| medium_office | 1 | 18,587 | 3,400,192 | 321,089 | 3,721,281 | 200.2 | 3,646,037 | 104,988 | 3,751,025 | 201.8 |
| small_office | 1 | 1,660 | 431,478 | 11,231 | 442,708 | 266.7 | 308,290 | 31,708 | 339,997 | 205.3 |
| secondary_school | 10 of 31 | 20,379 | 5,061,231 | 396,175 | 5,457,408 | 267.8 | 4,045,666 | 763,758 | 4,809,423 | 235.5 |
| single_family | 10 of 66 | 2,612 | 133,711 | 59,503 | 193,203 | 74.0 | 252,189 | 293,570 | 545,759 | 209.0 |
| **All 28** | 28 | 50,057 | 11,681,675 | 1,872,214 | 13,553,875 | 270.8 | 10,387,384 | 2,265,280 | 12,652,664 | 252.6 |

For reference, UBEM-MCP's totals for all 106 buildings are 27,958,810 kWh electricity,
8,530,163 kWh gas, 36,488,973 kWh site energy (164,695 m²).

HVAC systems chosen by URBANopt (column `hvac_system_as_built`): PSZ-AC with gas heating
for the restaurants, the small office and all 10 schools of the subset; PVAV with reheat for
the hotel; VAV with reheat (chiller, cooling tower, gas boiler) for the medium office; gas
furnace + central air conditioner for the houses.

## 11. Things to know before using the numbers

1. **Coverage.** The main result covers the stratified subset only: 29 of the 106
   buildings (9 restaurant / hotel / office, 10 of 31 schools, 10 of 66 houses), of which
   28 finished and 1 failed. The three largest schools (15,968–17,425 m²) and the largest
   "single_family" building (17,177 m²) are outside the subset by construction (every 3rd /
   every 6th building counted from the smallest). Totals over the subset are not district
   totals.
2. **Prototype mismatches in the standard mapper.** The 3 quick-service restaurants were
   modelled with the FullServiceRestaurant prototype and the 4-story hotel with the
   LargeHotel prototype (section 5). Supplementary run A gives the same buildings with the
   QuickServiceRestaurant / SmallHotel prototypes, through a non-standard mapper subclass.
3. **One failure.** way_399725111 (full_service_restaurant) has no result in the main file
   (EnergyPlus fatal error caused by a 0.02 m² sliver zone that URBANopt's zoning makes on a
   1.61 m footprint edge). Supplementary run C gives it with a slightly simplified
   footprint (−2.06 % area).
4. **Houses are not a like-for-like vintage.** URBANopt has no pre-1980 residential
   template; the houses are IECC 2006 envelopes with SEER 15 / AFUE 0.80 equipment, an
   energy recovery ventilator and ENERGY STAR-level appliances, for IECC zone 3B rather
   than 2B, with 3 bedrooms regardless of size, as a rectangular box rather than the
   footprint. Water heating and gas appliance energy therefore do not scale with floor
   area. In UBEM-MCP 7 of the 66 "single_family" buildings are shops, a pub and similar and
   32 have no stated use; in URBANopt all of them are detached houses. Supplementary run B
   shows the 10 subset houses with OpenStudio-HPXML defaults instead of the template.
5. **Floor area and EUI for houses.** Use `urbanopt_floor_area_m2` (conditioned area, equal
   to the UBEM-MCP gross floor area). URBANopt's `floor_area_sqft` / "Total Building Area"
   is twice that for the houses because it includes the attic.
6. **Commercial geometry assumptions differ from the DOE prototypes**: 30 % window-to-wall
   ratio and 3.6 m floor-to-floor height for every building, one blended space type per
   story, perimeter/core zoning from the footprint with one single-zone system per zone
   for the small buildings. Several buildings have many EnergyPlus unmet cooling hours
   (column `sql_unmet_occ_cooling_hr`; more than 300 h in 9 of the 18 finished commercial buildings, up to 739 h in the hotel), i.e. some zones are not held at
   set point; we did not change sizing or zoning.
7. **Simulation settings are URBANopt defaults**: 1 time step per hour, calendar year 2017
   (starts on a Sunday), neighbours as shading with 3 m per story.
8. **UBEM-MCP reference columns.** `ubem_mcp_baseline_eui_kwh_m2` is UBEM-MCP's own column;
   it implies a modelled floor area (baseline_kwh / EUI) that differs from
   `gross_floor_area_m2` of the stock file by −4.9 % to +3.5 % for individual commercial
   buildings (e.g. medium office 19,233 vs 18,587 m²). `site_eui_kwh_m2` of URBANopt uses
   the URBANopt floor area, which equals the stock gross floor area within
   −0.84 % to +0.24 %.
9. **Six commercial results come from the pilot run** (same inputs, not re-simulated;
   section 7).
10. The supplementary runs are not URBANopt's standard workflow (A) or not the main choice
    (B, C); they are kept in separate files and are not mixed into the main CSV.
