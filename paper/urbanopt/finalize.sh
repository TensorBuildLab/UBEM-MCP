#!/bin/bash
# Collect all results into /work (run inside the container after the runs have ended).
U=/work/input/ubem_mcp_campus_results.csv
python3 /work/collect_results.py --run-dir /uo/campus/run/baseline_scenario \
  --mapping /work/project_inputs/building_mapping.csv --ubem $U \
  --subset-ids /work/project_inputs/subset_ids.txt --out-dir /work \
  --summary /work/urbanopt_campus_summary_by_archetype.csv --copy-reports /work/urbanopt_reports
python3 /work/collect_results.py --run-dir /uo/respilot/run/prototype_variant_scenario \
  --mapping /work/project_inputs/building_mapping.csv --ubem $U \
  --out-dir /work/supplementary --suffix _prototype_variant \
  --copy-reports /work/supplementary/reports_prototype_variant
python3 /work/collect_results.py --run-dir /uo/respilot/run/res_no_template_scenario \
  --mapping /work/supplementary/res_no_template_inputs/building_mapping.csv --ubem $U \
  --out-dir /work/supplementary --suffix _res_no_template \
  --copy-reports /work/supplementary/reports_res_no_template
python3 /work/collect_results.py --run-dir /uo/respilot/run/short_edge_fix_scenario \
  --mapping /work/project_inputs/building_mapping.csv --ubem $U \
  --out-dir /work/supplementary --suffix _short_edge_fix \
  --copy-reports /work/supplementary/reports_short_edge_fix
