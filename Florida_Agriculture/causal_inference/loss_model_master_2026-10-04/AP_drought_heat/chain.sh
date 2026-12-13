#!/bin/bash
D=/path/to/WxCrop/Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/AP_drought_heat
until grep -q "ALL DONE" $D/gridmet.log; do sleep 20; done
cd /path/to/WxCrop && OPENBLAS_NUM_THREADS=8 .venv/bin/python $D/build_county_daily.py > $D/build.log 2>&1 && OPENBLAS_NUM_THREADS=8 .venv/bin/python $D/select_D.py > $D/select.log 2>&1
echo CHAIN DONE >> $D/select.log
