#!/bin/bash
# Reruns, inside the mirror and through guard_run.py, every script whose result in the manuscript reads the hurricane daily table. One script at a time, in dependency order.
#   python make_mirror.py AM_hazard_H AN_assessment BE_review_checks BD_dollar_freeze_dryheat_test && bash rerun_dependents.sh            per-day table (mirror/)
#   BF_TABLE=deployed BF_MIRROR=mirror_control python make_mirror.py <same folders> && BF_MIRROR=mirror_control bash rerun_dependents.sh    control: deployed table (mirror_control/)
# With HAZARD_FITS=1 the form comparisons of AM_hazard_H are rerun first (about 25 minutes).
cd "$(dirname "$(readlink -f "$0")")"; PY=/path/to/WxCrop/.venv/bin/python; export BF_MIRROR=${BF_MIRROR:-mirror}; MIR=$BF_MIRROR; LOG=$MIR/dependents.log
run() { local t0=$(date +%s); local d=$(dirname "$1"); local b=$(basename "$1" .py); $PY guard_run.py "$MIR/$1" "${@:2}" > "$MIR/$d/$b.log" 2>&1; echo "$1 exit=$? seconds=$(( $(date +%s) - t0 ))" >> $LOG; }
if [ "$HAZARD_FITS" = 1 ]; then for s in single_factor_auc joint_factor_fit fit_H_windonly_shapes fit_H_rain_powers fit_H_extra fit_H_remaining_windonly fit_H_remaining fit_H_all_multipliers fit_H_pair_multipliers fit_H_windonly_families fit_H_product_terms fit_H; do run AM_hazard_H/$s.py; done; fi
run AH_new_S/external_checks_nass_ufifas.py
run AN_assessment/production_record_checks_2026-11-12.py
run BE_review_checks/check_outside_intervals.py
run AN_assessment/fit_kappa_claim.py
run AN_assessment/did_claim.py
run BE_review_checks/check_loyo_brier.py
run AN_assessment/rebuild_assessment_v4.py
run AN_assessment/dollar_accuracy.py assessment_vs_rma_all_storm_county_months_v4.csv dollar_accuracy_v4.json
run BD_dollar_freeze_dryheat_test/paper_table.py
run BF_extra/tier_and_case.py
echo "ALL DONE" >> $LOG
