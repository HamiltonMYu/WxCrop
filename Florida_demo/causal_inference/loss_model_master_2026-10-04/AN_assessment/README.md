# AN. Linking step: H threshold → S_g / claim probability → dollars (2026-10-10)

## Structure
```
H (pure meteorology, any land)
  └─ threshold: H<1 baseline; 1–2 mild (claim 35%); 2–4 likely (50%); ≥4 severe (81%)   ← AM_hazard_H/H_calibration_table_v21.csv
      └─ each crop group: eta_g = theta_g · phi_g(t)^0.43 · H
            S_g = 1 − exp(−eta_g)                       expected loss fraction (unconditional, see the 2026-11-10 addendum; the earlier label "conditional loss fraction" was inaccurate)
            P_g = 1 − (1 − b_g) · exp(−k_g · eta_g)     claim probability (zero-inflation layer, fitted here)
            expected loss fraction = P_g · S_g
                └─ dollars: insurance equivalent = P_g · LC(S_g) · insured amount (LC converts d to loss cost through the county coverage-level mix)
                          production scale = S_g / κ · field value (crop groups with insured share ≥20%), expected = P_g × that
```

## Claim probability layer (`fit_kappa_claim.py` → `kappa_claim.json`)
Bernoulli likelihood, Florida county × crop group × month, outcome = the county crop group has a weather-cause payment in that month, leave-one-year-out. k_g: citrus 2.2, cotton 2.3, tobacco 2.3, other fruit 2.1, vegetables 1.6, peanut 6.6, grain 12.2, sugarcane 0. Baseline claim probability b_g: vegetables 0.145, peanut 0.105, grain 0.072, cotton 0.067, citrus 0.002. On the 1,679 rows with H≥1 the leave-one-year-out Brier is 0.177 (climatology baseline 0.223). Decile calibration: predicted 0.06→observed 0.05 … predicted 0.57→0.63, 0.83→0.76, monotone and close to the diagonal.

## Implementation
- Appended block at the end of `Agents/Geospatial_Loss_Reporting_Agent.py`: `assess_storm_risk(county, day, window_days=3)`. `_lc_of_d` does the deductible conversion. `coverage_weights_county_year_group.csv` (this folder) gives the coverage-level weights per county × year × crop group.
- `api.py`: `GET /v1/crop/storm-assessment?county=&date=&window_days=`.
- `Agents/Crop_Chat_Agent.py`: new tool `storm_assessment` (definition, `_QUESTION_TOOLS`, `_dispatch_impl` branch). Backups `*.bak-20261010`.
- Fix: the annual insured amount had been summed 12 times over the months (the storm-index endpoint was affected in the same way, now changed to mean). S multiplied directly by the insured amount was changed to go through LC.

## Check (expected insurance-equivalent dollars vs retrospective model U1 vs actual RMA)
| County / day | H | Tier | This endpoint | U1 (v6) | Actual |
|---|---|---|---|---|---|
| DeSoto 2022-09-28 (Ian) | 28.3 | severe | $56.1M | $49.5M | $46.7M |
| Collier 2017-09-10 (Irma) | 16.9 | severe | $14.7M | $11.6M | $12.4M |
| Polk 2024-10-10 (Milton) | 10.1 | severe | $12.5M | $35.5M | $19.7M |
| Charlotte 2022-09-28 (Ian) | 30.0 | severe | $16.7M | $2.0M | $2.4M |
| Alachua 2022-09-28 | 1.3 | mild | $0.0M | $0.1M | $0.0M |
| Hendry 2015-07-15 | 0.0 | baseline | 0 | $0.1M | $0.1M |

The order of magnitude matches U1. A single county can be off by a factor of 2–8 (Charlotte high, Polk low), which is the normal gap between a daily index and a monthly settlement model. The endpoint returns U1 and the actual value alongside for comparison.

## Limits
Precomputed for 2004–2024. The forecast period waits for the real-time wind source module. The S/P parameters come from insured crops (credibility labels are given per crop group). Only hurricane wind and rain are covered. The field-value table for citrus is the 2023-24 FCS, and the insured share may be larger than 1.

## Full check and the correction of the third error (2026-10-10)

All county-months of 2004–2024 whose monthly maximum H ≥ 1 (1,188) were run through the endpoint on the peak day and compared with the actual RMA weather-cause payments and with U1 (v6) (`assessment_vs_rma_all_storm_county_months*.csv`).

**The first full check exposed the third error**: the expected dollars at the middle tier (H 1–4) were almost zero (among county-months with actual payments >$100,000, the median of predicted ÷ actual was 0.01). The cause was converting with LC(county-mean d). Loss cost is a convex function, and when the county-mean loss rate is below the deductible (usually 25%), LC is zero, yet some farms in the county always exceed the deductible and are paid. U1 does not have this problem because it was fitted directly on LC and carries a farm-level latent distribution with σ=0.20. The fix: `_lc_of_d` now takes the expectation of LC under d ~ N(S, 0.2017²) (the σ fitted by U1) (Gauss–Hermite, 40 points), the same approach as the intervals of N_map_module.

| Sample | County-months | Total predicted/actual (U1) | Spearman (U1) | County-months with actual >$100,000: within 2× (U1) | Median ratio (U1) |
|---|---|---|---|---|---|
| Before the fix, H ≥ 1 | 1,188 | 0.70 (1.17) | 0.51 (0.69) | 0.20 (0.47) | 0.01 (0.95) |
| **After the fix, H ≥ 1** | 1,188 | **0.90** (1.17) | **0.67** (0.69) | 0.36 (0.47) | 0.56 (0.95) |
| After the fix, H ≥ 2 | 536 | 1.00 (1.23) | 0.78 (0.78) | 0.42 (0.55) | 0.84 (1.14) |
| After the fix, H ≥ 4 | 229 | 1.01 (1.18) | 0.87 (0.87) | 0.47 (0.60) | 1.12 (1.15) |

By year (actual >$5M): 2004 1.49, 2005 1.04, 2016 0.78, 2017 0.75, 2018 1.12, 2020 0.32, 2021 0.65, 2022 0.97, 2023 1.05, 2024 0.54. U1 gives 1.32, 1.60, 1.14, 0.62, 0.61, 1.08, 1.46, 1.26, 0.97, 1.10 for the same years.

Reading: after the fix the endpoint's dollars rank county-months with H ≥ 2 the same as U1 and the total is closer to 1. The scatter at the single county-month level is still larger than for U1 (within 2×: 0.42 versus 0.55), with 2020 and 2024 systematically low and 2004 high. Every dollar figure returned by the endpoint should be shown alongside U1 and the actual value of the same month and not quoted alone.

**The three errors in the dollar step** (all fixed): the annual insured amount summed 12 times over months, S multiplied directly by the insured amount without the deductible, and the deductible computed from the county-mean d while ignoring heterogeneity within the county. Each of them was off by an order of magnitude or zeroed the middle tier, and none of them showed up in the six example counties. Only the full check found them.

**The fourth error (fixed 2026-11-17)**: `coverage_weights_county_year_group.csv` stores the layer-by-layer stripped share L_k / Σ_{j≥k} L_j (the highest non-zero level is always 1, row sums about 2). `_lc_of_d` normalized it by the row sum and treated it as shares, which raised the weight of the low-deductible levels and made loss cost too high (1.38 times in total over all 1,188 rows). The table has no generating script, is coded by crop year but was looked up by calendar year, and the insured amount was the mean of the calendar-year months. It was replaced by `coverage_shares_county_group_month.csv.gz` (county × crop group × loss month, insured amount and insured-amount-weighted shares, generated from the unit table, consistent with the fitting panel) and is looked up by month. Rerun v4: of the 215 county-months >$100k, 92% are within 10×, 80% within 5×, 40% within 2×, median ratio 0.75, and the total over all rows is 0.92. See `docs/DOLLAR_OUTPUTS_2026-11-12.md`.

## Main output changed to a percentage (2026-10-10, user decision)
The endpoint's `primary_output` field and the `summary` text lead with "the expected loss of each crop group as a percentage of field value" (P_g·S_g/κ), followed by the conditional loss fraction and the claim probability. Dollars become secondary, give only the order of magnitude, and are shown alongside U1 and the actual payment of the same month. The chat tool description was changed in step. Basis: the percentage was validated on three sets of external labels (NASS, UF/IFAS, StormEvents). Dollars are only the percentage times known quantities, and the share of single county-months within 2× is only about 40%.

## Degraded live path (2026-10-10)
`assess_storm_risk_live(county, day, window_days≤3)`: for dates outside the precomputed range (2025-01-01 to yesterday) it takes, per day, the HRRR analysis daily maximum gust (county p90 ÷ 1.3, reading only GUST by `.idx` byte ranges) and the AORC county-mean daily rainfall, and computes H, S_g, P_g and dollars with the **HRRR-specific parameters** (`AH_new_S/hrrr_params_v21.json`, AI README §4). The endpoint `/v1/crop/storm-assessment` and the chat tool switch to it automatically when the precomputed path returns a "precomputed" error. The result carries `path: live_hrrr_aorc_degraded` and a note on the degradation. It takes about 3–4 s per day (24 hourly HRRR fields + AORC).
Check: DeSoto 2024-10-10 on the degraded path gives H 2.83 (likely tier) and citrus expected loss 9% (the precomputed path gives the severe tier and about 30%), which shows the low HRRR core wind speed. Polk 2025-09-15 gives H 0.07 baseline, and the inputs are complete.
Not done: forecast dates (NBM wind + NBM rain) and the parametric wind field from the hurricane center track, still item 1 of the roadmap.

## Freeze axis linked (2026-10-10)
`assess_freeze_risk(county, day, window_days≤3)`, `load_freeze_index_day(day)` (appended block at the end of `Geospatial_Loss_Reporting_Agent.py`). `/v1/crop/storm-assessment?hazard=freeze`, `/v1/crop/storm-index?hazard=freeze`. The chat tool `storm_assessment` gains a `hazard` parameter. The map gains a "Show freeze loss index" button (sharing the date box). Thresholds: F<1 baseline (claim 2.7%), 1–2 mild (7.5%), 2–5 likely (12–19%), ≥5 severe (61%). The precomputed range is 2004–2025 (ERA5 snapshot), and there is no real-time temperature path. Check: Polk 2010-01-10 severe tier (F 6.2, coldest night −4.2 °C). Polk 2023-07-15 baseline. The hurricane path is unaffected.

## Addendum (2026-11-10): S_g is an unconditional mean, and P_g·S_g discounts zero payments twice (post-hoc check)

While checking the relation of P_g and S_g during paper writing, we found that S_g was fitted to d by least squares over all county × group × month rows (including rows with d=0). It is therefore the **unconditional** mean of d given H, and not the "loss fraction given that a loss occurs". The label "S_g conditional loss fraction (if a loss occurs)" in the structure diagram of this README was inaccurate. The check used the full-sample parameters of AW (θ_g consistent with the paper) and k_g, b_g of `kappa_claim.json` in this folder on the Florida panel (insured-amount weighted, not leave-one-year-out):

| Row set | n | ΣS/Σd | Σ(P·S)/Σd | Weighted mean P | Share with d>0 | ρ(S,d) | ρ(P·S,d) |
|---|---|---|---|---|---|---|---|
| Storm rows w≥18 | 1,837 | 1.00 | 0.56 | 0.28 | 0.37 | 0.417 | 0.467 |
| H≥1 | 1,598 | 1.00 | 0.57 | 0.30 | 0.40 | 0.413 | 0.468 |
| 1≤H<2 | 838 | 1.03 | 0.22 | 0.17 | 0.23 | 0.141 | 0.234 |
| H≥4 | 342 | 1.01 | 0.74 | 0.58 | 0.74 | 0.584 | 0.586 |
| Storm rows with d>0 | — | 0.70 | — | — | — | — | — |

Reading: the total ratio of S is 1.00, which shows that S has already averaged in the months with zero payment. After multiplying by P the total is only 0.56 of the record (0.22 for the mild tier), so the expected loss is underestimated by about half. On rows with d>0 S/d=0.70, which also shows that S is not a conditional mean. The ranking of P·S is in fact better (0.467 versus 0.417) because P brings in the zero-inflation information. The severe tier (H≥4, P near 1) is affected little, which is why the dollar check table in this folder (severe days such as DeSoto/Collier) did not show the problem.

Pending (decision on the paper side): (a) keep S_g as the unconditional expected loss fraction, report P_g separately as the claim probability, and stop calling P·S the expected loss. (b) Refit S_g on rows with d>0 to get a true conditional mean and then use P·S as the expectation, which would change θ_g, the map and the numbers in Results.

## Addendum (2026-11-11): whether the final answer takes S or P·S, and the effect on the validation Result (`ps_vs_s_loyo.py` → `ps_vs_s_loyo.json`)

The model is unchanged. Leave-one-year-out (in each fold θ, γ, a, w0 and k_g, b_g are refit on the other years), and all metrics of the paper's validation section are computed for S and for P·S. Storm rows w≥18 (1,837 rows):

| Metric | S | P·S |
|---|---|---|
| Spearman | 0.397 | **0.438** |
| Total ratio | **1.018** | 0.57 |
| Wind-class ratios 18–25 / 25–33 / 33–42 / ≥42 | **0.99 / 1.24 / 0.82 / 1.03** | 0.23 / 0.59 / 0.50 / 0.85 |
| Range of crop-group ratios (except sugarcane) | **0.76–1.27** | 0.21–0.63 |
| Top 20 county-months within 2× | **0.90** | 0.50 |

By H tier: for 1≤H<2 the total ratio is S 1.04 / P·S 0.24, for 2≤H<4 0.98 / 0.41, for H≥4 1.01 / 0.74. At H≥4 the Spearman is the same for both (0.546 / 0.538).

Result: the numbers now in the paper's validation section (0.40, 1.02, wind class 0.82–1.24, crop group 0.77–1.27, top 20 85%) are all for S. The assistant had used P·S as the final answer, but the validation supporting it was done on S. If the final answer returns to P·S, the ranking rises by 0.04, but the total ratio, the wind-class and crop-group calibration and the top-20 hits all fail (the total is only 57% of the record, and the mild tier 24%). S is the well-calibrated expected loss. P·S ranks better because P brings in the zero-inflation information, but its magnitude is wrong.

## Addendum (2026-11-11): design-based test of the claim probability layer P_g (`did_claim.py` → `did_claim.json`)

The four checks of the paper's third question, with the dependent variable changed to the label that P_g is fitted to: pos = 1[the county crop group has a weather-cause payment in that month]. Treatment T_H=1[H≥2], county × group and month fixed effects, clustered by year, insured-amount weighted (AW panel 24,053 rows, 760 treated). The claim share is 0.49 in treated months and 0.10 in untreated months.

| Check | Result | Pass |
|---|---|---|
| 1 Effect | +0.357 [0.279, 0.435] | Yes |
| 2 Leads/lags k=−3…+3 | −0.08 [−0.19, 0.03], −0.04 [−0.14, 0.05], +0.04 [−0.03, 0.12]. Month of the event +0.36. After: −0.00, +0.01, +0.01. All intervals contain zero | Yes |
| 3 Tiers (0,1) / [1,2) / [2,4) / ≥4 | +0.04, +0.14, +0.30, +0.60, rising tier by tier | Yes |
| 4 Model-implied (P_g from the full-sample parameters of kappa_claim as dependent variable) | +0.307, inside [0.279, 0.435] | Yes |
| By group: design β̂_g and model-implied | citrus 0.56/0.43, cotton 0.57/0.51, peanut 0.49/0.52, grain 0.24/0.33, vegetables 0.15/0.11, tobacco 0.17/0.22, other fruit 0.11/0.06, sugarcane −0.14/−0.16. The model values of all 8 groups are inside the design intervals | Yes |

Result: P_g is supported not only by the Brier score but also passes the same design test as S_g.

## Addendum (2026-11-11): dollar accuracy after removing the P factor (`rebuild_assessment_v3.py` → `assessment_vs_rma_all_storm_county_months_v3.csv`, `dollar_accuracy.py v3 → dollar_accuracy_v3.json`)

With the assistant changed to S as the expected loss and dollars = LC(S)×insured amount, the same 1,188 county-months with H≥1 were rerun through the endpoint (month-end date, window = number of days in the month, H taken as the monthly maximum, phenology at the peak day). For the 215 county-months with payments >$100k:

| Metric | Retrospective model U1 | Daily endpoint v2 (P×LC×L) | **Daily endpoint v3 (LC×L)** |
|---|---|---|---|
| Within 10× | 0.921 | 0.828 | **0.935** |
| Within 5× | 0.814 | 0.660 | **0.800** |
| Within 2× | 0.470 | 0.358 | **0.400** |
| Median ratio | 0.948 | 0.558 | **1.045** |
| Middle tier 1≤H<4 median ratio / share below half | 0.587 / 0.414 | 0.229 / 0.681 | **0.684 / 0.422** |

With the P factor removed, the dollar calibration of the daily endpoint is close to that of the retrospective model, and the middle tier is no longer systematically low by three quarters. H agrees with v2 in 85% of county-months (the differences come from the different definitions of v2's "30-day window at the peak day" and the present "monthly maximum of the calendar month"). `_DOLLAR_CAVEAT` in the code and the chat tool description were updated to 92%/94% and "about two thirds".

In addition: the paper's validation statement "top 20 county-months within 2×" changed from 85% (AH, parameters before AU) to 90% (`ps_vs_s_loyo.json` S column, leave-one-year-out with the current parameters).

### v3 dollars: finer multiple bands, by tier, by size (2026-11-11)

215 county-months >$100k, daily endpoint v3 (LC×L): within 1.25× 16%, within 1.5× 25%, within 2× 40%, within 3× 63%, within 5× 80%, within 10× 93%. Ratio quartiles 0.46 / 2.58 (U1: 0.45 / 2.06). By tier: elevated median 0.57 (within 2× 28%), likely 0.78 (38%), severe 1.61 (49%). By size: $0.1–1M median 1.38 (within 2× 27%), $1–10M 1.00 (56%), >$10M 0.79 (68%). Total ratio: 1.06 on the >$100k rows, 1.38 on all 1,188 rows (v2 had 0.90). The reason all rows run high: S is the unconditional mean including zero months, and the within-county spread of LC is represented by N(S, 0.2²), which has no point mass at zero payment, so LC(S) is overestimated when S is small. The P factor of v2 partly offset this in the total, at the cost of the single county-month calibration. The typical error is a factor of 2.5 up or down, and large payments (>$10M) are the most accurate.
