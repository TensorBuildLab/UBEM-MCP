#!/bin/bash
# Chain of URBANopt runs for the UBEM-MCP campus comparison.
# Run inside the container (image urbanopt-cli:1.3.0-os3.10.0), detached:
#     docker exec -d urbanopt-campus bash /work/run_all.sh
# Projects (see README.md for how they were created):
#     /uo/campus     main project (uo create --combined), standard Baseline mapper
#     /uo/respilot   copy of the project used for the residential pilot and for the
#                    two supplementary scenarios
# runner.conf has num_parallel = 2 in both; the steps run one after the other, so
# never more than 2 simulation processes at a time.
# `uo` is called from /uo (a folder without a Gemfile) with absolute paths.

cd /uo || exit 1
L=/work/logs
log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >> $L/run_all.log; }

# ---- step 1: main run, stratified subset (29 buildings; 6 of them already done in the pilot)
log "step 1 start: main run, stratified subset"
cp /work/project_inputs/baseline_scenario_subset29.csv /uo/campus/baseline_scenario.csv
( time uo run --feature /uo/campus/campus_feature_file.json --scenario /uo/campus/baseline_scenario.csv ) > $L/main_run_subset29.log 2>&1
log "step 1 uo run exit=$?"
( time uo process --default --feature /uo/campus/campus_feature_file.json --scenario /uo/campus/baseline_scenario.csv ) > $L/main_process_subset29.log 2>&1
log "step 1 uo process exit=$?"
mkdir -p /work/urbanopt_reports/scenario_subset29
cp /uo/campus/run/baseline_scenario/default_scenario_report.* /work/urbanopt_reports/scenario_subset29/ 2>/dev/null
touch $L/STEP1_DONE

# ---- step 2 (supplementary): hotel as SmallHotel, quick-service restaurants as QuickServiceRestaurant
log "step 2 start: supplementary prototype variant"
( time uo run --feature /uo/respilot/campus_feature_file.json --scenario /uo/respilot/prototype_variant_scenario.csv ) > $L/variant_prototype_run.log 2>&1
log "step 2 uo run exit=$?"
( time uo process --default --feature /uo/respilot/campus_feature_file.json --scenario /uo/respilot/prototype_variant_scenario.csv ) > $L/variant_prototype_process.log 2>&1
log "step 2 uo process exit=$?"
touch $L/STEP2_DONE

# ---- step 3 (supplementary): the 10 subset houses without a residential template
log "step 3 start: supplementary residential run without template"
( time uo run --feature /uo/respilot/campus_feature_file_res_no_template.json --scenario /uo/respilot/res_no_template_scenario.csv ) > $L/variant_res_no_template_run.log 2>&1
log "step 3 uo run exit=$?"
( time uo process --default --feature /uo/respilot/campus_feature_file_res_no_template.json --scenario /uo/respilot/res_no_template_scenario.csv ) > $L/variant_res_no_template_process.log 2>&1
log "step 3 uo process exit=$?"
touch $L/STEP3_DONE

# ---- step 4: main run extended with the remaining 56 houses (finished datapoints are skipped)
log "step 4 start: main run, extension with the remaining 56 houses"
cp /work/project_inputs/baseline_scenario_subset29_plus_56houses.csv /uo/campus/baseline_scenario.csv
rm -f /uo/campus/run/baseline_scenario/baseline_scenario.csv /uo/campus/.baseline_scenario.csv.backup
( time uo run --feature /uo/campus/campus_feature_file.json --scenario /uo/campus/baseline_scenario.csv ) > $L/main_run_extension56.log 2>&1
log "step 4 uo run exit=$?"
( time uo process --default --feature /uo/campus/campus_feature_file.json --scenario /uo/campus/baseline_scenario.csv ) > $L/main_process_extension56.log 2>&1
log "step 4 uo process exit=$?"
touch $L/STEP4_DONE
log "all steps done"
