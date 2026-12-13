#!/bin/bash
# After adopt_perday_table.py: reruns in place, in dependency order, every script whose result in the manuscript or in the product reads the hurricane daily table.
cd "$(dirname "$(readlink -f "$0")")/.."; PY=/path/to/WxCrop/.venv/bin/python; LOG=BF_perday_wind_table_check/rerun_in_place.log; : > $LOG
run() { local t0=$(date +%s); local d=$(dirname "$1"); local b=$(basename "$1" .py); (cd "$d" && $PY "$b.py" "${@:2}" > "/tmp/claude-1004/s/737114920727/scratchpad/inplace_$b.log" 2>&1); echo "$1 exit=$? seconds=$(( $(date +%s) - t0 ))" >> $LOG; }
run AN_assessment/fit_kappa_claim.py
run AM_hazard_H/rebuild_H_calibration_table.py
run AH_new_S/external_checks_nass_ufifas.py
run AN_assessment/production_record_checks_2026-11-12.py
run BE_review_checks/check_outside_intervals.py
run AN_assessment/did_claim.py
run BE_review_checks/check_loyo_brier.py
run AN_assessment/rebuild_assessment_v4.py
run AN_assessment/dollar_accuracy.py assessment_vs_rma_all_storm_county_months_v4.csv dollar_accuracy_v4.json
run BD_dollar_freeze_dryheat_test/paper_table.py
for s in single_factor_auc joint_factor_fit fit_H_windonly_shapes fit_H_rain_powers fit_H_extra fit_H_remaining_windonly fit_H_remaining fit_H_all_multipliers fit_H_pair_multipliers fit_H_windonly_families fit_H_product_terms fit_H; do run AM_hazard_H/$s.py; done
echo "ALL DONE" >> $LOG
