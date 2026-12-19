#!/bin/bash
# Continuation of run_all_part2.sh, which was stopped (wrapper only) while its step 2
# `uo run` (supplementary A) was running. Reason: the last school of the main run takes
# longer than expected, so supplementary B is also run in the free slot instead of
# waiting for the main run to end. Still never more than 2 simulation processes:
# the main run has one datapoint left (1 process) and the supplementary runs use 1 process
# while the main run is alive.
#     docker exec -d urbanopt-campus bash /work/run_all_part3.sh

cd /uo || exit 1
L=/work/logs
log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >> $L/run_all.log; }
set_parallel() { python3 - "$1" <<'EOF'
import json, sys
p = "/uo/respilot/runner.conf"
c = json.load(open(p)); c["num_parallel"] = int(sys.argv[1]); json.dump(c, open(p, "w"), indent=2)
EOF
}
main_running() { pgrep -f "uo run --feature /uo/campus/campus_feature_file.json" > /dev/null; }
suppl_a_running() { pgrep -f "uo run --feature /uo/respilot/campus_feature_file.json" > /dev/null; }

# ---- step 2 (supplementary A) was started by run_all_part2.sh: wait for it, post-process
while suppl_a_running; do sleep 15; done
log "step 2 uo run ended"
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

# ---- step 3 (supplementary B): the 10 subset houses without a residential template
if main_running; then set_parallel 1; np=1; else set_parallel 2; np=2; fi
log "step 3 start: supplementary B, residential run without template ($np process(es))"
( time uo run --feature /uo/respilot/campus_feature_file_res_no_template.json --scenario /uo/respilot/res_no_template_scenario.csv ) > $L/variant_res_no_template_run.log 2>&1
log "step 3 uo run exit=$?"
( time uo process --default --feature /uo/respilot/campus_feature_file_res_no_template.json --scenario /uo/respilot/res_no_template_scenario.csv ) > $L/variant_res_no_template_process.log 2>&1
log "step 3 uo process exit=$?"
touch $L/STEP3_DONE

# ---- end of step 1 (main run): wait for it, then post-process
while main_running; do sleep 15; done
log "step 1 uo run ended"
( time uo process --default --feature /uo/campus/campus_feature_file.json --scenario /uo/campus/baseline_scenario.csv ) > $L/main_process_subset29.log 2>&1
log "step 1 uo process exit=$?"
touch $L/STEP1_DONE

# The extension of the main run to the remaining 56 houses (scenario file
# project_inputs/baseline_scenario_subset29_plus_56houses.csv) was prepared but NOT run:
# together with the steps above it would have exceeded the 2.5 h limit for the runs.
log "all steps done"
