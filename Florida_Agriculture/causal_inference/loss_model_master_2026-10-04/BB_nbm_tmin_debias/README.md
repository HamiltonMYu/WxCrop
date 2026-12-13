# BB. Calibration of the NBM minimum-temperature correction (2026-11-18)

> **Adopted on 2026-11-18**: 1.2 °C (≤132 h) and 2.7 °C (>132 h) are written into `Agents/Hazard_Layers.py` (`NBM_TMIN_SHIFT_C`), and wxcrop-app was restarted. "deployed" below refers to the 3.0 / 3.6 °C in use before the change.

`policy.json` was frozen before any new NBM field was read and before any number in this directory was computed. This directory only calibrates and **does not change product code**. The current value in `Agents/Hazard_Layers._nbm_tmin_debias` is still 3.0 °C subtracted for ≤132 h and 3.6 °C for longer leads (fading out between 10 and 15 °C).

## What the correction is for
The freeze forecast path uses the NOAA NBM 12-hour minimum temperature in place of PRISM. The forecast field is smoother than the observed one, and the freeze index counts only the side that is "colder than the design temperature" (F = weighted mean over field grid points of (T_design − T_min)+), so without a correction the forecast index is systematically too small. The aim of the correction is set as: **the forecast index reaches each tier as often as the analysis field does**. The functional form is unchanged: v − k·clip((15 − v)/5, 0, 1), with one constant k for each of the two lead-time segments.

## Why 3.0 / 3.6 °C is too large
The current values come from a comparison in the 2025–26 winter that used only grid points where the "**observed** minimum temperature is close to its design temperature". This selects on the outcome: the selected points are those that happened to be unusually cold that night, and on this subset any forecast looks too warm. Raw NBM − PRISM (°C, [95% bootstrap by night]) over six winters, 907 nights × 4666 field grid points:

| Lead time | All field grid points | Selected by observation (observed within 1 °C of design temperature) | Forecast value ≤0 | 0–3 | 3–6 | 6–10 | 10–15 |
|---|---|---|---|---|---|---|---|
| 12 h | +1.35 [+1.24, +1.46] | +2.29 [+1.78, +2.78] | +0.15 [-0.14, +0.44] | +0.69 [+0.46, +0.94] | +1.23 [+0.98, +1.48] | +1.55 [+1.34, +1.75] | +1.84 [+1.66, +2.03] |
| 24 h | +1.35 [+1.23, +1.47] | +2.33 [+1.85, +2.84] | +0.13 [-0.15, +0.45] | +0.67 [+0.45, +0.91] | +1.21 [+0.97, +1.45] | +1.56 [+1.34, +1.79] | +1.86 [+1.68, +2.06] |
| 48 h | +1.33 [+1.21, +1.44] | +2.35 [+1.85, +2.89] | +0.16 [-0.10, +0.46] | +0.81 [+0.55, +1.04] | +1.23 [+1.00, +1.48] | +1.62 [+1.41, +1.85] | +1.86 [+1.67, +2.05] |
| 72 h | +1.34 [+1.22, +1.45] | +2.41 [+1.97, +2.87] | +0.24 [-0.05, +0.54] | +0.93 [+0.69, +1.18] | +1.34 [+1.12, +1.58] | +1.66 [+1.45, +1.89] | +1.86 [+1.70, +2.04] |
| 120 h | +1.32 [+1.19, +1.45] | +2.70 [+2.28, +3.14] | +0.34 [+0.02, +0.67] | +0.91 [+0.58, +1.23] | +1.29 [+1.00, +1.57] | +1.54 [+1.30, +1.79] | +1.78 [+1.58, +2.00] |
| 168 h | +1.24 [+1.07, +1.40] | +3.88 [+3.40, +4.40] | +0.76 [+0.14, +1.35] | +1.19 [+0.71, +1.64] | +1.52 [+1.18, +1.87] | +1.47 [+1.16, +1.77] | +1.38 [+1.13, +1.63] |

Selecting by observation reproduces +2.3 to +3.9 °C, which is where the current 3.0 / 3.6 came from. Binned by **forecast value**, the bins that can fall below the design temperature (≤0 to 6 °C) are only +0.1 to +1.3 °C too warm (≤120 h).

At county level (raw NBM against the analysis table):

| Lead time | Coldest field grid point bias, all nights | Same, county-nights with analysis F>0 | F bias, all nights | F bias, county-nights with analysis F>0 |
|---|---|---|---|---|
| 12 h | +1.81 | +2.64 | -0.038 | -0.56 |
| 24 h | +1.81 | +2.70 | -0.039 | -0.58 |
| 48 h | +1.80 | +2.71 | -0.041 | -0.60 |
| 72 h | +1.82 | +2.77 | -0.044 | -0.65 |
| 120 h | +1.83 | +3.05 | -0.054 | -0.78 |
| 168 h | +1.75 | +4.48 | -0.082 | -1.18 |

The coldest grid point is about +1.8 °C too warm over all nights, +2.6 to +3.1 °C on county-nights with analysis F>0 (≤120 h) and +4.5 °C at 168 h. This is smoothing of the extremes and not a constant offset at every grid point. The bias of F averages only −0.04 to −0.08 °C over all nights (the all-night mean of analysis F is 0.10 °C, and it is 0 on most county-nights) and is −0.6 to −1.2 °C on county-nights with analysis F>0.

## Calibration criteria and results
Primary criterion (equal counts): at each lead time, k is taken from a grid of 0.0–3.6 in steps of 0.1 so that "number of county-nights with forecast Fz_C ≥ 1.3 ÷ number of county-nights with analysis Fz_C ≥ 1.3" is closest to 1. Secondary criterion (reported alongside only): the nightly insured-amount-weighted loss ratio closest to 1 (S = 1 − exp(−θ φ^γ Fz_C²), deployed parameters, nights from 2020-11 to 2024-12). The forecast cloud multiplier uses NBM cloud cover from the same forecast cycle chain as the minimum temperature (`build_cloud_mult.py`, all 907 nights × 6 lead times were retrieved). Number of county-nights at which the analysis field reaches each tier: elevated 1712, likely 217, severe 68.

Six winters, by lead time:

| Lead time | k (equal counts) | k (equal loss) | Count ratio k=0 | Count ratio k* | Count ratio current | Loss ratio k=0 | Loss ratio k* | Loss ratio current |
|---|---|---|---|---|---|---|---|---|
| 12 h | 1.0 | 0.8 | 0.626 | 0.99 | 1.928 | 0.605 | 1.125 | 3.077 |
| 24 h | 1.0 | 0.8 | 0.629 | 0.999 | 1.921 | 0.584 | 1.096 | 3.031 |
| 48 h | 1.1 | 1.1 | 0.622 | 1.006 | 1.889 | 0.504 | 1.022 | 2.77 |
| 72 h | 1.3 | 1.2 | 0.602 | 1.013 | 1.838 | 0.468 | 1.046 | 2.541 |
| 120 h | 1.5 | 2.1 | 0.505 | 0.995 | 1.737 | 0.302 | 0.744 | 1.641 |
| 168 h | 2.7 | 3.6 | 0.238 | 1.014 | 1.429 | 0.03 | 0.407 | 0.777 |

At 168 h the k for equal loss sits at the upper limit of the grid, 3.6 (loss ratio 0.777 there), so equal loss is not reached within the grid.

Pooled by segment (county-night counts of the lead times added, then the ratio taken):
- **≤132 h (12, 24, 48, 72, 120 h): k = 1.2**, pooled count ratio 1.011, pooled loss ratio 1.038 at this k. The k for equal loss is 1.1. The range of per-lead-time k* within the segment is 0.5 °C (not more than 0.5).
- **>132 h (168 h): k = 2.7**, count ratio 1.014, loss ratio 0.407 at this k.

**Adopted values (by the pre-registered criteria): 1.2 °C for ≤132 h and 2.7 °C for >132 h.** The current values are 3.0 / 3.6.

Six winters at the adopted values, by lead time (state level means nights on which "any county in the state reaches the tier": hit / miss / false alarm. Intervals are 95% bootstrap by night):

| Lead time | k | Count ratio elevated | Nightly loss ratio | Adopted: elevated | Adopted: severe | k=0: elevated | k=0: severe | Current: elevated | Current: severe |
|---|---|---|---|---|---|---|---|---|---|
| 12 h | 1.2 | 1.075 [0.88, 1.31] | 1.26 [0.82, 1.99] | 45/22/19 | 6/0/5 | 35/32/10 | 4/2/0 | 57/10/53 | 6/0/15 |
| 24 h | 1.2 | 1.075 [0.88, 1.3] | 1.229 [0.73, 1.95] | 46/21/18 | 6/0/4 | 35/32/10 | 3/3/0 | 56/11/57 | 6/0/15 |
| 48 h | 1.2 | 1.052 [0.85, 1.29] | 1.084 [0.63, 1.7] | 47/20/18 | 6/0/2 | 36/31/7 | 3/3/0 | 56/11/48 | 6/0/16 |
| 72 h | 1.2 | 0.968 [0.8, 1.16] | 0.988 [0.57, 1.49] | 46/21/16 | 5/1/3 | 35/32/3 | 2/4/0 | 56/11/48 | 6/0/14 |
| 120 h | 1.2 | 0.882 [0.71, 1.07] | 0.631 [0.26, 0.98] | 44/23/12 | 2/4/1 | 35/32/4 | 2/4/0 | 53/14/41 | 6/0/7 |
| 168 h | 2.7 | 1.014 [0.78, 1.31] | 0.407 [0.14, 0.8] | 39/28/21 | 3/3/0 | 17/50/4 | 1/5/0 | 46/21/33 | 5/1/3 |

## Holdout tests
A: calibrated on 2020/21–2023/24 (segment values 1.1 / 3.2. Per lead time 12 h 0.9, 24 h 0.9, 48 h 1.0, 72 h 1.3, 120 h 2.1, 168 h 3.2. The range within the segment is 1.2, above 0.5) and tested on 2024/25–2025/26. In direction A the loss-ratio column has only the 61 nights of November–December of 2024, where the analysis loss is almost zero, so it is **not usable**.

| Lead time | Rule | k | Count ratio | elevated hit / miss / false alarm | likely | severe | County-night POD | FAR | CSI | Loss ratio |
|---|---|---|---|---|---|---|---|---|---|---|
| 12 h | calibrated | 1.1 | 0.982 | 25/15/8 | 7/4/4 | 4/0/2 | 0.643 | 0.345 | 0.48 | 0.775 |
| 12 h | none | 0.0 | 0.611 | 19/21/5 | 5/6/1 | 3/1/0 | 0.513 | 0.161 | 0.467 | 0.035 |
| 12 h | deployed | 3.0 | 1.719 | 33/7/21 | 9/2/10 | 4/0/7 | 0.784 | 0.544 | 0.405 | 41.305 |
| 24 h | calibrated | 1.1 | 0.991 | 25/15/8 | 6/5/3 | 4/0/2 | 0.635 | 0.359 | 0.468 | 0.848 |
| 24 h | none | 0.0 | 0.611 | 19/21/4 | 5/6/1 | 3/1/0 | 0.512 | 0.162 | 0.466 | 0.023 |
| 24 h | deployed | 3.0 | 1.712 | 32/8/23 | 9/2/10 | 4/0/8 | 0.764 | 0.554 | 0.392 | 39.102 |
| 48 h | calibrated | 1.1 | 0.976 | 28/12/8 | 7/4/4 | 4/0/1 | 0.635 | 0.349 | 0.474 | 1.159 |
| 48 h | none | 0.0 | 0.625 | 20/20/3 | 4/7/1 | 3/1/0 | 0.517 | 0.172 | 0.467 | 0.03 |
| 48 h | deployed | 3.0 | 1.707 | 33/7/20 | 9/2/12 | 4/0/9 | 0.775 | 0.546 | 0.401 | 42.069 |
| 72 h | calibrated | 1.1 | 0.936 | 28/12/6 | 4/7/3 | 4/0/2 | 0.656 | 0.299 | 0.513 | 0.527 |
| 72 h | none | 0.0 | 0.63 | 21/19/1 | 4/7/3 | 2/2/0 | 0.523 | 0.169 | 0.473 | 0.003 |
| 72 h | deployed | 3.0 | 1.676 | 34/6/19 | 9/2/12 | 4/0/7 | 0.799 | 0.523 | 0.426 | 24.689 |
| 120 h | calibrated | 1.1 | 0.92 | 30/10/7 | 3/8/2 | 2/2/0 | 0.65 | 0.294 | 0.511 | 0.181 |
| 120 h | none | 0.0 | 0.512 | 24/16/2 | 3/8/0 | 2/2/0 | 0.434 | 0.152 | 0.403 | 0.0 |
| 120 h | deployed | 3.0 | 1.844 | 35/5/17 | 7/4/10 | 4/0/3 | 0.887 | 0.519 | 0.454 | 13.417 |
| 168 h | calibrated | 3.2 | 1.4 | 27/13/12 | 3/8/6 | 2/2/1 | 0.638 | 0.544 | 0.362 | 4.747 |
| 168 h | none | 0.0 | 0.261 | 11/29/2 | 2/9/0 | 1/3/0 | 0.212 | 0.19 | 0.202 | 0.0 |
| 168 h | deployed | 3.6 | 1.575 | 31/9/15 | 3/8/10 | 3/1/2 | 0.672 | 0.573 | 0.353 | 11.084 |

B: calibrated on 2024/25–2025/26 (segment values 1.2 / 2.3. Per lead time 12 h 1.2, 24 h 1.1, 48 h 1.2, 72 h 1.3, 120 h 1.3, 168 h 2.3) and tested on 2020/21–2023/24 (605 loss nights).

| Lead time | Rule | k | Count ratio | elevated hit / miss / false alarm | likely | severe | County-night POD | FAR | CSI | Loss ratio |
|---|---|---|---|---|---|---|---|---|---|---|
| 12 h | calibrated | 1.2 | 1.172 | 20/7/11 | 6/2/1 | 2/0/3 | 0.73 | 0.377 | 0.507 | 1.26 |
| 12 h | none | 0.0 | 0.648 | 16/11/5 | 4/4/1 | 1/1/0 | 0.547 | 0.156 | 0.497 | 0.605 |
| 12 h | deployed | 3.0 | 2.243 | 24/3/32 | 7/1/11 | 2/0/8 | 0.821 | 0.634 | 0.339 | 3.049 |
| 24 h | calibrated | 1.2 | 1.158 | 20/7/10 | 5/3/1 | 2/0/2 | 0.717 | 0.381 | 0.497 | 1.229 |
| 24 h | none | 0.0 | 0.655 | 16/11/6 | 4/4/1 | 0/2/0 | 0.541 | 0.174 | 0.486 | 0.585 |
| 24 h | deployed | 3.0 | 2.236 | 24/3/34 | 7/1/11 | 2/0/7 | 0.823 | 0.632 | 0.341 | 3.005 |
| 48 h | calibrated | 1.2 | 1.109 | 19/8/10 | 5/3/1 | 2/0/1 | 0.724 | 0.347 | 0.523 | 1.084 |
| 48 h | none | 0.0 | 0.617 | 16/11/4 | 3/5/1 | 0/2/0 | 0.526 | 0.147 | 0.483 | 0.505 |
| 48 h | deployed | 3.0 | 2.164 | 23/4/28 | 7/1/7 | 2/0/7 | 0.818 | 0.622 | 0.349 | 2.742 |
| 72 h | calibrated | 1.2 | 0.966 | 18/9/10 | 6/2/1 | 1/1/1 | 0.682 | 0.294 | 0.531 | 0.988 |
| 72 h | none | 0.0 | 0.56 | 14/13/2 | 3/5/0 | 0/2/0 | 0.491 | 0.123 | 0.46 | 0.468 |
| 72 h | deployed | 3.0 | 2.084 | 22/5/29 | 7/1/8 | 2/0/7 | 0.817 | 0.608 | 0.36 | 2.525 |
| 120 h | calibrated | 1.2 | 0.742 | 13/14/5 | 6/2/0 | 0/2/1 | 0.545 | 0.265 | 0.456 | 0.631 |
| 120 h | none | 0.0 | 0.496 | 11/16/2 | 2/6/0 | 0/2/0 | 0.43 | 0.133 | 0.403 | 0.302 |
| 120 h | deployed | 3.0 | 1.575 | 18/9/24 | 7/1/5 | 2/0/4 | 0.702 | 0.554 | 0.375 | 1.632 |
| 168 h | calibrated | 2.3 | 0.654 | 12/15/7 | 3/5/0 | 0/2/0 | 0.422 | 0.354 | 0.343 | 0.3 |
| 168 h | none | 0.0 | 0.202 | 6/21/2 | 0/8/0 | 0/2/0 | 0.179 | 0.116 | 0.175 | 0.03 |
| 168 h | deployed | 3.6 | 1.21 | 15/12/18 | 5/3/3 | 2/0/1 | 0.589 | 0.513 | 0.364 | 0.77 |

Reading: the ≤132 h segment is stable, with the two directions giving 1.1 and 1.2. On the holdout winters the count ratio at 12–72 h lies between 0.94 and 1.17, and all severe nights at 12–48 h are hit. The >132 h segment is unstable, with the two directions giving 3.2 and 2.3. On the holdout winters the count ratio at 168 h is 1.40 and 0.65 and the CSI is 0.34–0.36, equal to the current 3.6.

## Check of the order of correction
The product corrects on the NBM grid first and then reprojects bilinearly, while this calibration corrects afterwards on the PRISM grid. Using the pre-registered sampling (every second freeze night, 23 nights in all, at 48 and 168 h), the native grids were read again and the county F compared. At k=1.0 the largest difference is 0.0028 / 0.0024 °C, with the current values 0.0251 / 0.0196 °C, and there are 0 tier differences. In addition, without reading new data, all county-nights of AZ `county_night_forecast.csv` (computed with the current values in the product's order) were compared: the largest difference is 0.0409 °C and there are 0 tier differences. The raw F and the cloud multiplier agree exactly with AZ (largest difference 0). Verdict: **not significant** (threshold 0.05 °C or any tier different), so the calibration keeps the correction applied afterwards.

## Limitations
- The adopted values and the downstream AZ v2 table are on the same six winters. The holdout shows only that the ≤132 h segment is stable. The >132 h segment has only one lead time, 168 h, its value is unstable, and even with equal counts at that lead time the nightly loss ratio is only 0.407 (large events are flattened).
- The per-lead-time k* at 120 h is 1.5, above the segment value. At the adopted value the count ratio at that lead time is 0.882 and the loss ratio 0.631. In the direction-A calibration k* at 120 h was 2.1.
- Equal counts holds only for the elevated tier. At the adopted values the county-night counts of the likely and severe tiers are too high at ≤72 h (see AZ v2).
- The loss ratio is determined by a few freeze nights and its intervals are wide. The panel ends in 2024-12, and the last two winters have almost no loss nights.
- The bootstrap by night does not account for spatial correlation, so the intervals are narrow. 1 night × lead time has no NBM minimum temperature (2021-01-22, 12 h), and 7 use a cycle 6 hours earlier. Segment assignment follows the nominal lead time.
- Only the current functional form was fitted. Other forms, such as a quantile mapping by forecast value, were not tried.

## Deviations from policy.json
The criteria, grid, segments, holdouts and intervals follow policy.json and were not changed after the results were seen. There are only three deviations, none of which touches the criteria: (1) `tmin_pairs.npz` is the build result of the same script in a session temporary directory, copied in unchanged (`check_order.py` re-read the native grids at 46 nights × lead times and found them consistent, and the raw county F agrees exactly with all county-nights of the AZ csv), and it was not rerun in this directory. (2) There are three extra files, the shared module `common.py`, `tables.md` and `order_check.json`, which the output list of the policy does not name. (3) The intermediate file `order_check_fields.npz` in the list was not produced (the check results are written directly to `order_check.json`). Besides the pre-registered sampling, the order check also compared the current values on all county-nights of AZ, which is an additional report.

## Files
`policy.json`. `build_tmin_pairs.py` → `tmin_pairs.npz` (grid pairs of raw NBM and PRISM, 88 MB, not committed). `build_cloud_mult.py` → `cloud_mult.npz` (533 s, 12 threads, about 22,000 Range reads, not committed). `common.py` (loading, and index, loss and detection functions). `check_order.py` → `order_check.json`. `calibrate.py` → `calibration.json`, `tables.md` (about 10 s). Run: `/path/to/WxCrop/.venv/bin/python <script>`, cost $0.
