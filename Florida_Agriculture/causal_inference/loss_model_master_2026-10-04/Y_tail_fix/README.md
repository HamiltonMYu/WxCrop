# Y. Fixing "large counties under-predicted": four hypotheses and the real diagnosis (2026-10-05)

`policy.json` is frozen first. U1_final under-predicts by more than 3× in 56 of the 131 storm county-months with observed ≥$1M.

| Variant | Pooled ratio | 2017 | 2024 | Irma | Michael | Ian | Milton | Large counties within two times | Under-prediction >3× | Top 20 county-months predicted/observed | All checks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| U1_final | 1.20 | 0.75 | 0.93 | 0.52 | 0.46 | 0.95 | 0.91 | 0.41 | 56 | 0.86 | Pass |
| H1 within-county hurricane wind area fraction + within-county maximum exposure | 1.23 | **0.84** | **1.00** | **0.62** | 0.50 | 1.04 | 1.02 | 0.43 | 54 | **0.95** | Pass |
| H2 convex wind response | 1.21 | 0.74 | 0.93 | 0.50 | 0.49 | 1.04 | 0.92 | 0.40 | 56 | 0.92 | Pass |
| H3 σ grows with the hazard index | 1.19 | 0.75 | 0.93 | 0.52 | 0.48 | 0.95 | 0.91 | 0.40 | 55 | 0.86 | Pass |
| H4 = H1 + H3 | 1.22 | 0.82 | 0.99 | 0.60 | 0.49 | 1.04 | 1.03 | 0.42 | 54 | 0.95 | Pass |

H1 works but is limited: Irma 0.52→0.62, Milton 0.91→1.02, top 20 largest county-months 0.86→0.95. The convex response learned γ≈1.3 and is useless. The coefficient of the heteroscedastic σ was pushed to 0 by the data.

## Diagnosis: what is under-predicted is not the "heavy-damage tail"
The 54 county-months that H1 still under-predicts by more than 3× were split up. Their county p90 wind exposure has a median of only 10.7 m/s (the median for well-predicted large counties is 43), the hurricane wind-speed area fraction is 0 in all of them, and the observed loss cost has a median of only 0.09. But their liability is huge (citrus $1.09 billion, vegetables $1.04 billion), so the dollar amounts are large. Only 39% of their observed losses are hurricane-caused.
Distribution of event months: counties around 2024-10 (wind 25), counties around 2017-09 (wind 32), 2024-03, 2023-09, 2004-08, 2011-09, 2023-04, 2024-02. Half are months without a cyclone.
**So "large counties under-predicted" is essentially two known things: claims for citrus and vegetables at the storm periphery (20–35 m/s) are higher than the model's moderate wind response, and excess-moisture claims in months without a cyclone are invisible to the model.** Weighting the tail more heavily and adding convexity are not the right treatment. What needs to change is the response shape in the moderate wind-exposure range (citrus fruit drop starts at tropical-storm strength) and the rainfall representation in non-storm months.

Products: `policy.json`, `fit_tail.py`, `predictions.csv.gz`, `summary.json`, `run.log`, `run_colname_fail.log`.

## Exposure-response calibration (H1, binned by county p90 wind exposure, liability-weighted loss cost, observed vs predicted)
| Wind exposure m/s | Citrus observed/predicted | Vegetables | Cotton |
|---|---|---|---|
| 20–25 | 0.016 / 0.010 (0.63) | 0.030 / 0.020 (0.66) | 0.061 / 0.044 (0.71) |
| 25–30 | 0.026 / 0.037 (1.42) | 0.009 / 0.024 (2.6) | 0.089 / 0.067 (0.75) |
| 30–35 | 0.074 / 0.074 (1.00) | 0.012 / 0.068 (5.8) | 0.279 / 0.175 (0.63) |
| 35–40 | 0.203 / 0.217 (1.07) | 0.041 / 0.046 (1.13) | 0.168 / 0.361 (2.1) |
| 40–50 | 0.341 / 0.404 (1.18) | 0.065 / 0.106 (1.6) | 0.302 / 0.357 (1.18) |
| 50–80 | 0.369 / 0.458 (1.24) | 0.121 / 0.139 (1.15) | 0.443 / 0.338 (0.76) |
The high-wind tiers are calibrated or even slightly over-predicted. Systematic under-prediction occurs only at the 20–25 m/s tropical-storm-strength periphery (0.63–0.71 for all three crops). The heavy tail is not the problem. The response shape at moderate periphery winds is.

## Temporal transfer (`temporal_transfer.json`, U1+H1, trained on the years of one side only)
| Train → test | Total ratio | Beats zero (years) | Storm-month Spearman | Large counties within two times | Year by year |
|---|---|---|---|---|---|
| 2004–2014 → 2015–2024 | **1.02** | **9/10** | 0.48 | 0.36 | Irma 0.90, Ian 1.08, Milton 0.92. 2019 1.72 |
| 2004–2018 → 2019–2024 | 1.15 | 5/6 | 0.46 | 0.36 | 2022 1.23, 2024 1.01 |
| 2015–2024 → 2004–2014 | **1.95** | 4/11 | 0.42 | 0.44 | 2008 11.7, 2007 3.2, 2014 3.3 |
Forward transfer holds: using only years before 2014, the totals of Irma, Ian and Milton are predicted to within ±10%. Backward transfer fails: the model trained on recent data over-predicts the early years by a factor of two, because the inflation of insurance reference yields, the rise in coverage levels and the change in claiming behavior are one-way drifts. The R of citrus absorbed part of this (it varies with year as an input), and the other crops have no corresponding variable.
Implication: the robustness of the payment-amount model depends on treating institutional variables (liability, coverage-level mix, R) as inputs and not as constants. The meteorological exposure-response itself is stable across periods.

## Periphery fix (2026-10-05): tropical-storm-force extent — not adopted

Hypothesis: the 54 under-predicted county-months (median p90 dose 10.7 m/s, 20–25 m/s band ratio 0.77) reflect county-wide exposure to tropical-storm-force wind that the p90 dose misses. Test: H5 = H1 + `frac_cells_ge_18ms` (county-month max over storms from `storm_county_wind_dose.csv`; fixed scale p50 0 / p95 0.5 / p99 1.0; per-crop-group θ), LOYO 2004–2024, two within-county permutation seeds. Policy and script (`fit_periphery.py`) written before the run.

| Variant | pooled | storm Spearman | big within 2× | under >3× | 20–25 m/s band | Charley | Irma | Michael | Ian | Milton |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 (v6) | 1.226 | 0.461 | 0.427 | 54 | 0.774 | 0.686 | 0.616 | 0.502 | 1.041 | 1.024 |
| H5 | 1.228 | 0.461 | 0.427 | 55 | 0.776 | 0.657 | 0.615 | 0.503 | 1.045 | 1.020 |
| perm seed 1 | 1.226 | 0.466 | 0.420 | 53 | 0.768 | 0.673 | 0.595 | 0.504 | 1.043 | 1.023 |
| perm seed 2 | 1.220 | 0.465 | 0.427 | 54 | 0.765 | 0.660 | 0.592 | 0.499 | 1.036 | 1.024 |

Every metric of H5 lies inside the spread of the two permutation runs; the full-sample θ for the extent feature is ≈0 in every crop group (see `periphery_summary.json`). The periphery under-prediction is therefore not an exposure-extent problem that the HURDAT2 wind field can resolve. It is recorded as a data limitation: the mid-dose claims (citrus and vegetables at 10–25 m/s, excess-moisture months) are not separable from non-claiming county-months by any wind, rain, ponding or soil-moisture variable tested (R, S, T, U, Y). Map run stays at `censored_rma_v6`; no v7 built.
