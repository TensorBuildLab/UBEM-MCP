#!/bin/bash
# Continuation of run_all.sh. run_all.sh was stopped (only the wrapper script, not the
# `uo run` it had started) while its step 1 was running, so that one more supplementary
# run (C) could be added and the extension step (remaining 56 houses) could be dropped.
#
# Never more than 2 simulation processes at a time:
#   - supplementary A and then C run with ONE process, starting as soon as the main run
#     has only one datapoint left (its last, largest school), so the second slot is used;
#   - supplementary B starts after the main run has ended, with 2 processes.
#     docker exec -d urbanopt-campus bash /work/run_all_part2.sh

cd /uo || exit 1
L=/work/logs
R=/uo/campus/run/baseline_scenario
log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >> $L/run_all.log; }
set_parallel() { python3 - "$1" <<'EOF'
import json, sys
p = "/uo/respilot/runner.conf"
c = json.load(open(p)); c["num_parallel"] = int(sys.argv[1]); json.dump(c, open(p, "w"), indent=2)
EOF
}
main_running() { pgrep -f "uo run --feature /uo/campus/campus_feature_file.json" > /dev/null; }
unfinished() { n=0; for d in $R/*/; do [ -f $d/finished.job ] || [ -f $d/failed.job ] || n=$((n+1)); done; echo $n; }

# wait until the main run has at most one datapoint left
while main_running && [ "$(unfinished)" -gt 1 ]; do sleep 15; done
log "main run has $(unfinished) datapoint(s) left"

# ---- step 2 (supplementary A): hotel as SmallHotel, quick-service restaurants as QuickServiceRestaurant
set_parallel 1
log "step 2 start: supplementary A, prototype variant (1 process)"
( time uo run --feature /uo/respilot/campus_feature_file.json --scenario /uo/respilot/prototype_variant_scenario.csv ) > $L/variant_prototype_run.log 2>&1
log "step 2 uo run exit=$?"
( time uo process --default --feature /uo/respilot/campus_feature_file.json --scenario /uo/respilot/prototype_variant_scenario.csv ) > $L/variant_prototype_process.log 2>&1
log "step 2 uo process exit=$?"
touch $L/STEP2_DONE

# ---- step 3c (supplementary C): the restaurant that failed, with its 1.61 m footprint edge removed
log "step 3c start: supplementary C, way_399725111 with simplified footprint"
( time uo run --feature /uo/respilot/campus_feature_file_short_edge_fix.json --scenario /uo/respilot/short_edge_fix_scenario.csv ) > $L/variant_short_edge_fix_run.log 2>&1
log "step 3c uo run exit=$?"
( time uo process --default --feature /uo/respilot/campus_feature_file_short_edge_fix.json --scenario /uo/respilot/short_edge_fix_scenario.csv ) > $L/variant_short_edge_fix_process.log 2>&1
log "step 3c uo process exit=$?"
touch $L/STEP3C_DONE

# ---- end of step 1 (main run): wait for it, then post-process
while main_running; do sleep 15; done
log "step 1 uo run ended"
( time uo process --default --feature /uo/campus/campus_feature_file.json --scenario /uo/campus/baseline_scenario.csv ) > $L/main_process_subset29.log 2>&1
log "step 1 uo process exit=$?"
touch $L/STEP1_DONE

# ---- step 3 (supplementary B): the 10 subset houses without a residential template
set_parallel 2
log "step 3 start: supplementary B, residential run without template (2 processes)"
( time uo run --feature /uo/respilot/campus_feature_file_res_no_template.json --scenario /uo/respilot/res_no_template_scenario.csv ) > $L/variant_res_no_template_run.log 2>&1
log "step 3 uo run exit=$?"
( time uo process --default --feature /uo/respilot/campus_feature_file_res_no_template.json --scenario /uo/respilot/res_no_template_scenario.csv ) > $L/variant_res_no_template_process.log 2>&1
log "step 3 uo process exit=$?"
touch $L/STEP3_DONE

# The extension of the main run to the remaining 56 houses (scenario file
# project_inputs/baseline_scenario_subset29_plus_56houses.csv) was prepared but NOT run:
# together with the steps above it would have exceeded the 2.5 h limit for the runs.
log "all steps done"
