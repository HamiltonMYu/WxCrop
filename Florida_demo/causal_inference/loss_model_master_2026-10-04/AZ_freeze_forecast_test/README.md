# AZ. Reproducing the analysis-field Fz with the freeze forecast path

> **2026-11-18 the product was changed**: the NBM minimum-temperature correction in `Agents/Hazard_Layers.py` changed from 3.0 / 3.6 °C to the adopted values of this test, 1.2 / 2.7 °C (calibration in `../BB_nbm_tmin_debias/`). "deployed" in the v2 tables below means the earlier 3.0 / 3.6 °C.

This file has two parts: **v2 (2026-11-18, new design, below)** and v1 (2026-11-17, the then-current 3.0/3.6 rule, 67 freeze nights selected by outcome, kept afterwards).

# v2 (2026-11-18)

`policy_v2.json` was frozen before any v2 number was computed. The flaw of v1: the main table was computed only on the 67 freeze nights selected from the analysis field (selection by outcome, which favors a rule that over-forecasts by construction), only 48 h had all nights, and there was no "no forecast" comparison. The three principles of v2: the reference is the **analysis-field-driven index and loss** (not insurance payments directly), the sample is **all 907 nights of November–March** from 2020-11-01 to 2026-03-31 at six lead times, and a **baseline without a forecast** is shown side by side. The data are the grid pairing of `BB_nbm_tmin_debias/` and the forecast cloud-cover multipliers for all nights and all lead times. 1 night × lead time has no NBM minimum temperature and is not counted at that lead time.

Four approaches are compared: no correction (k=0), the **adopted values 1.2 / 2.7 °C** (≤132 h / >132 h, set in `BB_nbm_tmin_debias/calibration.json` by the rule "the number of times the elevated tier is reached equals that of the analysis field"), the current 3.0 / 3.6 °C, and the baseline "carry forward the analysis value of the latest observed night at forecast initialization" (1 previous night for 12 and 24 h, 2 previous nights for 48 h, 3 for 72 h, 5 for 120 h, 7 for 168 h). **The product code is unchanged**, and the adopted values are only a candidate awaiting a decision.

Procedure: `eval_forecast_fz_v2.py` → `eval_freeze_forecast_v2.json`, `tables_v2.md` (about 5 s).

## I. Index ranking, index tier, nightly loss (all nights)
County ranking ρ: on the 67 nights when the statewide maximum Fz_C of the analysis field reaches elevated, the median over nights of the Spearman correlation across 67 counties. The first number counts nights with a constant statewide forecast as 0 (main basis), the second counts only nights where it is defined (v1 basis). Count ratio = county-nights at which the forecast reaches the tier ÷ county-nights at which the analysis field reaches the tier ([night bootstrap 95%]). County-night POD/FAR/CSI are for elevated. State level = nights on which "any county in the state reaches the tier": hits/misses/false alarms. Same tier / within one tier = among county-nights on which the forecast or the analysis reaches elevated. Nightly loss ratio = loss computed from the forecast ÷ loss computed from the analysis field (deployed parameters, weighted by insured amount, nights from 2020-11 to 2024-12).

| Lead time | Approach | County ranking ρ (constant nights as 0) | ρ (defined only) | Count ratio elevated | likely / severe | County-night POD / FAR / CSI | State-level elevated | likely | severe | Same tier / within one tier | Nightly loss ratio |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12 h | no correction | 0.595 | 0.773 | 0.626 [0.5, 0.75] | 0.682 / 0.603 | 0.526 / 0.159 / 0.479 | 35/32/10 | 9/10/2 | 4/2/0 | 0.369 / 0.977 | 0.605 [0.33, 0.95] |
| 12 h | adopted 1.2/2.7 | 0.735 | 0.756 | 1.075 [0.87, 1.31] | 1.452 / 1.735 | 0.683 / 0.364 / 0.491 | 45/22/19 | 13/6/5 | 6/0/5 | 0.37 / 0.98 | 1.26 [0.78, 1.94] |
| 12 h | current 3.0/3.6 | 0.74 | 0.748 | 1.928 [1.6, 2.39] | 3.862 / 5.765 | 0.799 / 0.586 / 0.375 | 57/10/53 | 16/3/21 | 6/0/15 | 0.185 / 0.921 | 3.077 [2.15, 5.09] |
| 12 h | carry forward latest observation | 0.802 | 0.86 | 1.0 [0.77, 1.31] | 1.0 / 1.0 | 0.581 / 0.419 / 0.409 | 42/25/25 | 10/9/9 | 3/3/3 | 0.318 / 0.956 | 1.004 [0.51, 1.82] |
| 24 h | no correction | 0.649 | 0.801 | 0.629 [0.49, 0.77] | 0.636 / 0.559 | 0.523 / 0.167 / 0.474 | 35/32/10 | 9/10/2 | 3/3/0 | 0.371 / 0.977 | 0.584 [0.28, 0.98] |
| 24 h | adopted 1.2/2.7 | 0.749 | 0.781 | 1.075 [0.87, 1.31] | 1.419 / 1.603 | 0.67 / 0.377 / 0.477 | 46/21/18 | 12/7/5 | 6/0/4 | 0.36 / 0.98 | 1.229 [0.7, 1.9] |
| 24 h | current 3.0/3.6 | 0.755 | 0.759 | 1.921 [1.57, 2.44] | 3.668 / 5.515 | 0.787 / 0.59 / 0.369 | 56/11/57 | 16/3/21 | 6/0/15 | 0.186 / 0.927 | 3.031 [2.0, 5.1] |
| 24 h | carry forward latest observation | 0.802 | 0.86 | 1.0 [0.79, 1.3] | 1.0 / 1.0 | 0.581 / 0.419 / 0.409 | 42/25/25 | 10/9/9 | 3/3/3 | 0.318 / 0.956 | 1.004 [0.5, 1.87] |
| 48 h | no correction | 0.619 | 0.757 | 0.622 [0.47, 0.77] | 0.539 / 0.515 | 0.521 / 0.162 / 0.473 | 36/31/7 | 7/12/2 | 3/3/0 | 0.37 / 0.975 | 0.504 [0.21, 0.87] |
| 48 h | adopted 1.2/2.7 | 0.724 | 0.763 | 1.052 [0.87, 1.25] | 1.392 / 1.456 | 0.678 / 0.356 / 0.493 | 47/20/18 | 12/7/5 | 6/0/2 | 0.368 / 0.981 | 1.084 [0.63, 1.76] |
| 48 h | current 3.0/3.6 | 0.733 | 0.734 | 1.889 [1.52, 2.36] | 3.747 / 5.529 | 0.792 / 0.581 / 0.378 | 56/11/48 | 16/3/19 | 6/0/16 | 0.191 / 0.922 | 2.77 [1.85, 4.68] |
| 48 h | carry forward latest observation | 0.042 | 0.432 | 1.0 [0.7, 1.43] | 1.0 / 1.0 | 0.28 / 0.72 / 0.163 | 28/39/39 | 4/15/15 | 1/5/5 | 0.108 / 0.901 | 1.013 [0.38, 2.64] |
| 72 h | no correction | 0.574 | 0.744 | 0.602 [0.47, 0.74] | 0.493 / 0.397 | 0.511 / 0.152 / 0.468 | 35/32/3 | 7/12/3 | 2/4/0 | 0.37 / 0.972 | 0.468 [0.19, 0.78] |
| 72 h | adopted 1.2/2.7 | 0.691 | 0.723 | 0.968 [0.8, 1.16] | 1.35 / 1.25 | 0.673 / 0.305 / 0.519 | 46/21/16 | 10/9/4 | 5/1/3 | 0.388 / 0.981 | 0.988 [0.53, 1.51] |
| 72 h | current 3.0/3.6 | 0.726 | 0.731 | 1.838 [1.5, 2.27] | 3.627 / 5.5 | 0.806 / 0.561 / 0.397 | 56/11/48 | 16/3/20 | 6/0/14 | 0.207 / 0.92 | 2.541 [1.75, 4.22] |
| 72 h | carry forward latest observation | 0.0 | 0.385 | 1.0 [0.68, 1.51] | 1.0 / 1.0 | 0.196 / 0.804 / 0.108 | 20/47/47 | 2/17/17 | 0/6/6 | 0.066 / 0.886 | 1.02 [0.34, 2.85] |
| 120 h | no correction | 0.442 | 0.691 | 0.505 [0.37, 0.65] | 0.424 / 0.5 | 0.432 / 0.145 / 0.403 | 35/32/4 | 5/14/0 | 2/4/0 | 0.297 / 0.972 | 0.302 [0.1, 0.49] |
| 120 h | adopted 1.2/2.7 | 0.587 | 0.718 | 0.882 [0.72, 1.07] | 0.94 / 1.103 | 0.619 / 0.298 / 0.49 | 44/23/12 | 10/9/2 | 2/4/1 | 0.396 / 0.979 | 0.631 [0.23, 1.01] |
| 120 h | current 3.0/3.6 | 0.682 | 0.707 | 1.737 [1.47, 2.16] | 2.903 / 3.985 | 0.814 / 0.531 / 0.423 | 53/14/41 | 14/5/15 | 6/0/7 | 0.269 / 0.95 | 1.641 [0.95, 2.86] |
| 120 h | carry forward latest observation | 0.0 | 0.204 | 1.0 [0.68, 1.45] | 1.0 / 1.0 | 0.162 / 0.838 / 0.088 | 14/53/53 | 1/18/18 | 0/6/6 | 0.038 / 0.888 | 1.02 [0.37, 2.73] |
| 168 h | no correction | 0.0 | 0.52 | 0.238 [0.13, 0.36] | 0.134 / 0.206 | 0.199 / 0.165 / 0.191 | 17/50/4 | 2/17/0 | 1/5/0 | 0.115 / 0.942 | 0.03 [0.0, 0.07] |
| 168 h | adopted 1.2/2.7 | 0.401 | 0.5 | 1.014 [0.77, 1.34] | 0.783 / 1.044 | 0.53 / 0.477 / 0.357 | 39/28/21 | 6/13/4 | 3/3/0 | 0.296 / 0.982 | 0.407 [0.14, 0.78] |
| 168 h | current 3.0/3.6 | 0.5 | 0.519 | 1.429 [1.12, 1.85] | 1.806 / 1.618 | 0.639 / 0.553 / 0.357 | 46/21/33 | 8/11/13 | 5/1/3 | 0.263 / 0.965 | 0.777 [0.36, 1.39] |
| 168 h | carry forward latest observation | 0.0 | 0.078 | 1.0 [0.66, 1.45] | 1.0 / 1.0 | 0.101 / 0.899 / 0.053 | 11/56/56 | 0/19/19 | 0/6/6 | 0.042 / 0.876 | 1.021 [0.38, 2.88] |

## II. County-month end to end (county-month maximum Fz_C → S → d from insurance records), 2020-11 to 2024-12
Exposed rows (panel F>0): 867, of which 73 have payments. The three numbers are no correction / adopted / current, in that order.

| Lead time | Spearman of forecast S with d | Analysis S with d | Forecast S with analysis S | Total forecast S ÷ total analysis S |
|---|---|---|---|---|
| 12 h | 0.367 / 0.373 / 0.365 | 0.366 | 0.838 / 0.841 / 0.808 | 0.904 / 1.701 / 3.648 |
| 24 h | 0.371 / 0.373 / 0.366 | 0.366 | 0.839 / 0.846 / 0.795 | 0.921 / 1.733 / 3.692 |
| 48 h | 0.359 / 0.362 / 0.36 | 0.366 | 0.846 / 0.85 / 0.801 | 0.832 / 1.567 / 3.384 |
| 72 h | 0.353 / 0.365 / 0.358 | 0.366 | 0.809 / 0.853 / 0.795 | 0.748 / 1.426 / 3.118 |
| 120 h | 0.318 / 0.34 / 0.357 | 0.366 | 0.677 / 0.783 / 0.812 | 0.452 / 0.935 / 2.24 |
| 168 h | 0.298 / 0.369 / 0.371 | 0.366 | 0.47 / 0.762 / 0.797 | 0.053 / 0.651 / 1.174 |

Forecast versus analysis on the v1 basis (2021-01 to 2024-12, 48 h): no correction 0.386 versus 0.386, adopted 0.389 versus 0.386, current 0.385 versus 0.386 (v1 reported 0.385 versus 0.386).

## III. Product basis: 30-night window ending at the night, last 1, 2, 3 nights from the same NBM initialization
The window maximum is compared with the fully observed window. Tier-up event = a county-night where the tier of the fully observed window is higher than that of the window that "stops at the last observed night". Hit = the forecast window tier is not lower than that of the fully observed window. False tier-up = the forecast window tier is higher than that of the fully observed window (counted over all county-nights: 60769 for 1 night, 60367 for 2 nights, 59965 for 3 nights).

| Forecast nights | Approach | Count ratio elevated / likely / severe | Same tier (union) | State-level elevated hits/misses/false alarms | severe | Loss ratio | Tier-up events / hits / misses | False tier-up county-nights |
|---|---|---|---|---|---|---|---|---|
| 1 | no correction | 1.0 / 0.997 / 0.993 | 0.978 | 436/5/5 | 92/1/0 | 0.999 | 480 / 302 / 178 | 157 |
| 1 | adopted 1.2/2.7 | 1.028 / 1.031 / 1.039 | 0.953 | 440/1/7 | 93/0/2 | 1.034 | 480 / 402 / 78 | 641 |
| 1 | current 3.0/3.6 | 1.091 / 1.135 / 1.205 | 0.881 | 441/0/23 | 93/0/10 | 1.147 | 480 / 472 / 8 | 1932 |
| 1 | stop at last observed night | 0.976 / 0.968 / 0.967 | 0.968 | 432/9/0 | 90/3/0 | 0.97 | 480 / 0 / 480 | 0 |
| 2 | no correction | 0.996 / 0.986 / 0.977 | 0.963 | 434/7/4 | 91/2/0 | 0.991 | 921 / 578 / 343 | 209 |
| 2 | adopted 1.2/2.7 | 1.046 / 1.041 / 1.055 | 0.929 | 440/1/9 | 93/0/2 | 1.052 | 921 / 804 / 117 | 996 |
| 2 | current 3.0/3.6 | 1.14 / 1.225 / 1.319 | 0.819 | 441/0/36 | 93/0/17 | 1.238 | 921 / 913 / 8 | 3064 |
| 2 | stop at last observed night | 0.952 / 0.937 / 0.934 | 0.938 | 423/18/0 | 87/6/0 | 0.94 | 921 / 0 / 921 | 0 |
| 3 | no correction | 0.989 / 0.975 / 0.956 | 0.948 | 429/12/3 | 89/4/0 | 0.982 | 1361 / 820 / 541 | 247 |
| 3 | adopted 1.2/2.7 | 1.055 / 1.055 / 1.065 | 0.91 | 440/1/10 | 93/0/3 | 1.064 | 1361 / 1183 / 178 | 1249 |
| 3 | current 3.0/3.6 | 1.182 / 1.308 / 1.434 | 0.769 | 441/0/46 | 93/0/23 | 1.314 | 1361 / 1351 / 10 | 4062 |
| 3 | stop at last observed night | 0.928 / 0.905 / 0.902 | 0.909 | 414/27/0 | 84/9/0 | 0.91 | 1361 / 0 / 1361 | 0 |

## IV. Freeze-night statistics on the v1 basis (67 nights × 67 counties, selected by outcome, for comparison with v1 only)
Each cell: tier agreement (under-forecast, over-forecast) / rate at which the statewide highest tier is reached.

| Lead time | no correction | adopted | current |
|---|---|---|---|
| 12 h | 0.743 (0.211, 0.046) / 0.388 | 0.72 (0.139, 0.141) / 0.612 | 0.537 (0.08, 0.383) / 0.806 |
| 24 h | 0.742 (0.212, 0.047) / 0.373 | 0.718 (0.145, 0.138) / 0.612 | 0.541 (0.085, 0.374) / 0.791 |
| 48 h | 0.739 (0.214, 0.047) / 0.358 | 0.718 (0.144, 0.138) / 0.627 | 0.54 (0.084, 0.376) / 0.791 |
| 72 h | 0.741 (0.218, 0.041) / 0.328 | 0.725 (0.146, 0.129) / 0.567 | 0.553 (0.081, 0.366) / 0.791 |
| 120 h | 0.717 (0.251, 0.032) / 0.328 | 0.73 (0.169, 0.102) / 0.478 | 0.599 (0.077, 0.324) / 0.716 |
| 168 h | 0.656 (0.335, 0.009) / 0.149 | 0.69 (0.2, 0.11) / 0.433 | 0.645 (0.153, 0.202) / 0.537 |

## v2 Result
- **County ranking**: under the adopted values the median Spearman for 12–72 h is 0.756, 0.781, 0.763, 0.723 (v1 basis, where the v1 current rule gave 0.73–0.76). Counting nights with an all-zero forecast as 0 it is 0.735, 0.749, 0.724, 0.691. It is 0.587 at 120 h and 0.401 at 168 h. **At 12 and 24 h, carrying forward the observed ranking of the previous night (0.802) is higher than the forecast**, because freezes occur in runs. From 48 h the baseline drops to 0.042 and below, while the forecast stays near 0.7.
- **Tier**: under the adopted values the ratio of county-nights reaching elevated to the analysis field is 1.075, 1.075, 1.052, 0.968, 0.882, 1.014 (no correction is 0.60–0.63 for ≤72 h, 0.51 at 120 h and 0.24 at 168 h, and current is 1.74–1.93 and 1.43 at 168 h). County-night CSI (≤72 h) is 0.48–0.52 for adopted, 0.47–0.48 for no correction, 0.37–0.40 for current, and for the baseline 0.409 at 12/24 h and 0.163 and below from 48 h. Of the 6 severe nights, adopted hits all of them at 12, 24 and 48 h (false alarms on 5, 4 and 2 nights), hits 5 at 72 h, 2 at 120 h and 3 at 168 h. No correction hits 3 at 48 h. Current hits all but has false alarms on 16 nights. Under the adopted values the county-night counts for the two higher tiers run high at ≤72 h (likely 1.35–1.45, severe 1.25–1.74). **The share of county-nights in exactly the same tier (≤72 h) is only 0.36–0.39 for both no correction and adopted, and 0.19–0.21 for current**, and adopted is 0.98 within one tier. The forecast tells which nights and which counties, and does not give the exact tier of a county-night.
- **Loss**: the nightly loss ratio for adopted is 1.26, 1.229, 1.084, 0.988, then 0.631 at 120 h and 0.407 at 168 h (intervals are in the table and are wide). No correction is 0.47–0.61 for ≤72 h, 0.30 at 120 h and 0.03 at 168 h. Current is 2.5–3.1 for ≤72 h, 1.64 at 120 h and 0.78 at 168 h. The rank correlation of the county-month end-to-end S with the insurance d for adopted at each lead time is 0.373, 0.373, 0.362, 0.365, 0.34, 0.369, and for the analysis field 0.366. But when **every night of the month is replaced by the forecast and the monthly maximum is taken**, the total forecast S is 1.701, 1.733, 1.567, 1.426 times that of the analysis field (≤72 h, no correction 0.75–0.92, current 3.1–3.7). The maximum over about 30 noisy nights biases upward, and a correction that equalizes the nightly counts runs high on the monthly-maximum basis.
- **Product basis** (only the last 1–3 nights of the window are forecast): the loss ratio for adopted is 1.034 / 1.052 / 1.064, same tier 0.953 / 0.929 / 0.91, tier-up events hit 402/480, 804/921, 1183/1361, and false tier-ups are 641, 996, 1249 county-nights. No correction has loss ratios of 0.999 / 0.991 / 0.982 and same-tier values of 0.978 / 0.963 / 0.948, closer to the fully observed window, but it hits only 302, 578, 820 tier-up events and has 157, 209, 247 false tier-ups. Current has loss ratios of 1.147 / 1.238 / 1.314 and 1932, 3064, 4062 false tier-ups. That is, on the product basis adopted trades false tier-ups for hits relative to no correction (for the 1-night window 100 more hits and 484 more false tier-up county-nights), and relative to current it cuts false tier-ups to about one third and no longer inflates the loss.

## Are the v1 conclusions weakened under the adopted values
- "County ranking 0.73–0.76 within 3 days": **not weakened** (v1 basis 0.756, 0.781, 0.763, 0.723). On the stricter basis (all-zero nights as 0) it is 0.735–0.749, and 0.691 at 72 h (current 0.726), because with the smaller correction the all-zero freeze nights rise from 1–2 to 6–10. **New limitation**: at 12–24 h the ranking carried forward from the previous night's observation is no lower than the forecast.
- "Worse at 5 and 7 days": **holds and is clearer** (strict basis 0.587, 0.401, v1 basis 0.718, 0.5, and v1 had 0.71, 0.52). At 168 h the CSI is 0.36 for both adopted and current, and the nightly loss ratio is only 0.407.
- "The end-to-end rank correlation with insurance payments equals that of the analysis field": **not weakened** (v1 basis 48 h: 0.389 versus 0.386, v2 basis 0.34–0.37 at each lead time versus 0.366).
- The v1 Result that the "debiasing rule overshoots" is now quantified: under the adopted values tier agreement on freeze nights is 0.718 (under-forecast 0.144, over-forecast 0.138, 48 h), current 0.54 (over-forecast 0.38), no correction 0.74 (under-forecast 0.21). The rate at which the statewide highest tier is reached is 0.627 for adopted, 0.79 for current and 0.36 for no correction.

## Limits of v2
- The adopted values and these tables come from the same six winters. The hold-out test is in `BB_nbm_tmin_debias/` (for the ≤132 h segment the two directions give 1.1 and 1.2, stable. For the >132 h segment 3.2 and 2.3, unstable).
- The 24 h baseline uses the previous night (whose morning low shares the 12Z initialization), which is generous to the baseline. No baseline is given for the monthly-maximum basis (the monthly maximum of analysis values lagged by a few nights almost equals the analysis value, which is meaningless).
- The loss ratio is determined by a few freeze nights (wide intervals). The panel ends in 2024-12, and the last two winters have almost no loss nights. The night bootstrap does not account for spatial correlation.
- The product basis covers only 3 forecast nights (the 96 and 144 h fields of the same initialization were not read). The minimum temperatures for 7 night × lead-time cases were taken from a batch 6 hours earlier, so "the same initialization" is approximate for them.
- The correction is applied after reprojection, and the difference from the product order is not significant (`BB_nbm_tmin_debias/order_check.json`).
- There is no pass/fail criterion. This is a measurement. No metric was adjusted after seeing the results.

---

# v1 (2026-11-17; current 3.0/3.6 rule, freeze-night sample)

> 2026-11-18 correction: the "Limits and notes" first item of v1 originally said "the raw NBM is already slightly cold (−0.7 °C) at the coldest farmland grid cells". This was wrong. In the main table the bias of raw NBM at the coldest grid cell is +2.56 to +2.63 °C (warm), and −0.7 °C is the bias of the farmland-mean exceedance F. The sentence has been corrected.

`policy.json` was frozen before any NBM field was read. The question: how well can the freeze forecast path deployed in the product (NOAA NBM 12-hour minimum temperature + the deployed cold-night debiasing `_nbm_tmin_debias`, NBM nighttime cloud cover, the same design-temperature grid, the same county rule) reproduce the analysis-field county freeze index Fz_C (PRISM minimum temperature + ERA5 nighttime cloud, research table `AO_freeze/daily_freeze_2004_2026.npz`, i.e. the values the product returns for 2004–2026-03) at lead times from 12 hours to 7 days.

Data: the NBM core grib2 archive (noaa-nbm-grib2-pds, from 2020-11), read by `.idx` byte ranges with the same code as `Agents/Hazard_Layers._NbmExtra._read`. The minimum temperature is the 12-hour minimum ending at 12Z on day d+1 (the `_nbm_tmin_morning` rule), debiased and then interpolated bilinearly to the PRISM grid (`_reproject_to`). Cloud cover is the mean of the four instantaneous cloud covers at 12Z and 18Z on day d and 00Z and 06Z on day d+1 (the `_nbm_tcdc_night` rule), taken through the PRISM template to the 1 km county grid as a county mean (the product uses the gridMET 4 km template, with the same resolution). County F uses the farmland weights of `County_Daily_Freeze._cellmap()` and the product design-temperature grid, mult = exp(c (tcc − μ)/σ), with parameters in `fit_freeze_layer.json`, Fz_C = F·sqrt(mult). The raw NBM variant without debiasing is kept as well. No parameter is refit.

Procedure: `build_forecast_fz.py` (1,242 night × lead-time tasks, 10 threads, 202 s) → `county_night_forecast.csv` (83,214 rows, not committed) → `eval_forecast_fz.py` → `eval_freeze_forecast.json`.

## Sample
- Set (a) freeze nights: among the nights of November–March from 2020-11-01 to 2026-03-31, the 67 nights on which the statewide maximum Fz_C of the analysis field is ≥ 1.3 (elevated tier) (10, 5, 8, 4, 14, 26 per winter). All 6 lead times (12, 24, 48, 72, 120, 168 h, lead of the minimum-temperature field relative to 12Z on day d+1) were obtained, with no gaps in the archive.
- Set (b) all nights: the 907 nights of November–March of the same period, 48 h only.
- Cloud cover was always sampled from the same or an earlier initialization time, with no missing values.

## Main result one: freeze nights (67 nights × 67 counties), debiased / not debiased
Minimum-temperature bias and MAE are on counties with analysis Fz_C > 0, at the coldest farmland grid cell. The F bias is the county farmland-mean exceedance (°C). Spearman is the median over nights of the rank correlation across 67 counties. Tier agreement is the share of county-nights in the same tier (95% interval from a bootstrap of 1000 resamples by night). Under-forecast/over-forecast are the shares where the forecast tier is lower/higher than the analysis tier. Statewide highest tier reached = the share of nights on which the forecast reaches or exceeds the analysis field's highest tier of that night in any county of the state, and exact = exactly the same tier.

| Lead time | Tmin bias | Tmin MAE | F bias | Median Spearman | Tier agreement [95%] | Under-forecast, over-forecast | Statewide highest tier reached | Exact |
|---|---|---|---|---|---|---|---|---|
| 12 h | -0.43 / +2.56 | 2.43 / 2.84 | +1.20 / -0.72 | 0.75 / 0.77 | 0.54 [0.47, 0.60] / 0.74 | 0.08, 0.38 / 0.21, 0.05 | 0.81 / 0.39 | 0.43 / 0.36 |
| 24 h | -0.37 / +2.63 | 2.45 / 2.89 | +1.16 / -0.75 | 0.76 / 0.80 | 0.54 [0.47, 0.60] / 0.74 | 0.09, 0.37 / 0.21, 0.05 | 0.79 / 0.37 | 0.42 / 0.34 |
| 48 h | -0.38 / +2.61 | 2.44 / 2.86 | +1.16 / -0.76 | 0.73 / 0.76 | 0.54 [0.47, 0.61] / 0.74 | 0.08, 0.38 / 0.21, 0.05 | 0.79 / 0.36 | 0.43 / 0.33 |
| 72 h | -0.36 / +2.63 | 2.32 / 2.86 | +1.11 / -0.80 | 0.73 / 0.74 | 0.55 [0.49, 0.62] / 0.74 | 0.08, 0.37 / 0.22, 0.04 | 0.79 / 0.33 | 0.45 / 0.28 |
| 120 h | -0.07 / +2.92 | 2.13 / 3.09 | +0.89 / -0.97 | 0.71 / 0.69 | 0.60 [0.54, 0.66] / 0.72 | 0.08, 0.32 / 0.25, 0.03 | 0.72 / 0.33 | 0.46 / 0.33 |
| 168 h | +0.90 / +4.44 | 2.25 / 4.46 | +0.16 / -1.48 | 0.52 / 0.52 | 0.65 [0.59, 0.71] / 0.66 | 0.15, 0.20 / 0.34, 0.01 | 0.54 / 0.15 | 0.39 / 0.15 |

## Main result two: all 907 nights, 48 h, detection of "any county in the state reaches the tier"
| Tier | Analysis-field nights | Debiased: hits / misses / false alarms | Debiased POD / FAR | Not debiased: hits / misses / false alarms | Not debiased POD / FAR |
|---|---|---|---|---|---|
| elevated | 67 | 56 / 11 / 48 | 0.84 / 0.46 | 36 / 31 / 7 | 0.54 / 0.16 |
| likely | 19 | 16 / 3 / 19 | 0.84 / 0.54 | 7 / 12 / 2 | 0.37 / 0.22 |
| severe | 6 | 6 / 0 / 16 | 1.00 / 0.73 | 3 / 3 / 0 | 0.50 / 0.00 |

## Main result three: end to end, 48 h, winter panel 2021-01 to 2024-12
The rows of November–March of the panel `AO_freeze/panel_prism_winter.csv.gz` (2010 rows, 756 exposed rows with analysis F > 0, of which 72 have payments). County-month Fz = the maximum of Fz_C over the nights of the month. S_g = 1 − exp(−θ_g φ^γ Fz²), deployed parameters, not refit. Spearman and the total ratio are on exposed rows.

| Source | Spearman(S, d) | Total ratio | Spearman with analysis S | Citrus ρ / ratio | Vegetables ρ / ratio | Other fruit ρ / ratio |
|---|---|---|---|---|---|---|
| Analysis field (PRISM + ERA5, research table) | 0.386 | 0.39 | 1.00 | 0.68 / 0.30 | 0.34 / 0.88 | 0.51 / 0.24 |
| NBM forecast 48 h, debiased (deployed rule) | 0.385 | 1.15 | 0.81 | 0.64 / 0.83 | 0.33 / 2.76 | 0.51 / 0.91 |
| NBM forecast 48 h, not debiased | 0.386 | 0.31 | 0.83 | 0.66 / 0.22 | 0.34 / 0.76 | 0.48 / 0.24 |

## Result
- **Ranking is reproduced**: the debiased forecast has a median nightly county-ranking Spearman of 0.73–0.76 within 3 days, 0.71 at 5 days and 0.52 at 7 days. For end-to-end 48 h, the Spearman of S with the analysis S on exposed rows is 0.81, and the rank correlation with insurance payments is 0.385, the same as the analysis field's 0.386. Within 3 days the forecast gives the same county ranking as the analysis field, which is the deployed "which counties first" use.
- **Tier**: the deployed debiasing rule makes the forecast too cold. On counties with Fz_C > 0 the bias at the coldest grid cell is −0.4 °C (≤3 days), the farmland-mean exceedance F is high by +1.2 °C, county-nights are over-forecast by 37%, and tier agreement is only 0.54. The rate at which the statewide highest tier is reached is 0.79–0.81 (≤3 days), and all 6 severe nights are detected with false alarms on 16 nights. The non-debiased NBM is the opposite: F is low by −0.75 °C, tier agreement is 0.74 with 21% under-forecast, the rate at which the statewide highest tier is reached is only 0.33–0.39, and half of the severe nights are missed. The debiasing rule buys detection (elevated-tier POD 0.84 versus 0.54) and pays with false alarms (FAR 0.46 versus 0.16).
- **7 days**: the debiasing rule uses 3.6 °C at 168 h, the forecast turns warm (Tmin +0.9 °C), the Spearman falls to 0.52, and the rate at which the statewide highest tier is reached is 0.54.
- **The lead-time curve is flat**: from 12 h to 72 h the metrics hardly change. The error is set by the spatial error of the NBM minimum temperature itself (MAE 2.3–2.6 °C) and by the debiasing rule, not by the lead time.

## Limits and notes
- The debiasing rule (+3.0 / +3.6 °C, "grid cells near the design temperature", calibrated on the 2025–26 winter) overshoots in the 5.5 winters of this test. The raw NBM is warm by +2.6 °C at the coldest farmland grid cell (the extremes are smoothed), but the county farmland-mean exceedance F is low by only 0.75 °C, and a suitable correction is about one third to one half of the rule. Selecting calibration samples as "grid cells close to the design temperature" picks the grid cells where NBM is warm (selection by outcome), which may be why the calibrated amount is large. **This test follows the pre-registration and adjusts no parameter. Whether to change the rule is decided separately.**
- The coldest-cell comparison is affected by resolution (NBM 2.5 km interpolated bilinearly to PRISM 4 km and then the minimum taken). The F bias (farmland mean) is more stable.
- The analysis field itself uses ERA5 nighttime cloud and the forecast uses NBM cloud, and the difference between them enters mult. This test does not separate the contribution of cloud.
- The end-to-end sample has only 72 exposed rows with payments, and differences in within-group Spearman under 0.02 cannot be resolved. The total ratio of the analysis S over these 4 winters is 0.39 (the deployed model is low against the 2021–24 payments), and the debiased forecast's 1.15 is the result of F over-forecast offsetting the low model, not of a more accurate forecast.
- There are only 67 freeze nights, 6 severe-tier nights and 19 likely-tier nights. The night-bootstrap interval of tier agreement is about ±0.06.
- Not done: the operational intermediate 6-hourly cycles, NBM probability products, direct comparison with FAWN stations.

Run: build 202 s (10 threads, about 6,200 Range reads), eval about 1 min, cost $0.
