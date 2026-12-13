# F. Censored loss rate pilot: leave-one-year-out results (2026-10-04)

**Verdict: not passed under the three frozen pass rules (1/3). The online map output is unchanged.**

| Frozen check | Result | Note |
|---|---|---|
| wMAE better than all-zero in ≥2/3 of years | **Not passed** (1/21) | Loss cost is 0 in 97% of unit-months, so MAE naturally favors all-zero. The rule picked the wrong metric, but the rule was already frozen, so it is recorded as not passed. Supplementary metrics: wRMSE better than all-zero in 15/21 years and better than Tweedie in 13/21 years |
| Pooled predicted/observed total in [0.5, 2] | Passed (1.12) | Storm-month subset 0.94, Tweedie 1.22, uncensored variant 0.29, hurricane-only result variant 0.54 |
| Calibration slope closer to 1 than the uncensored version | **Not passed** (0.68 vs 0.97) | The slope of the uncensored version is close to 1 because it predicts almost only zeros, with a total of only 29% of observed. The slope metric cannot be used alone |

## Data
Unit = county × crop × insurance plan × calendar month, 2004-01–2024-12, 59,215 rows in total with weather. Positive weather-caused payments in 3,720 rows (hurricane only 902).
Weather-caused payments total $1,144M, of which hurricane-type $635M. 664 rows ($19.6M) were dropped for missing weather.

## Main readings (censored model, all leave-one-year-out)
- Pooled calibration deciles: top decile predicted $759M vs observed $703M. Deciles 4–7 overestimate by 1.3–2 times. The lowest three deciles are basically aligned.
- Median county-month Spearman 0.24 (all) and 0.29 (storm months). County-months with payments in storm months 0.51. AP 0.20 (all) and 0.29 (storm months).
- **Systematic underestimate in large-event years**: 2022 Ian observed $222M predicted $93M (citrus 190→58). 2024 Helene/Milton observed $195M predicted $98M (citrus 118→45, vegetables 62→22). 2017 Irma, in contrast, is overestimated (125→244, citrus 98→173, vegetables 11→52).
- Cause located: the county-mean monthly maximum gust in 2022-09 was 37.5 m/s, and for citrus μ=1−exp(−0.79×(37.5−21.6)/16.3)=0.54. After the 50% deductible the loss cost is only about 0.08, while the observed loss cost is far higher. The ERA5 0.25° county-mean gust flattens the hurricane wind field, and the linear above-threshold response is too gentle. This agrees with the August conclusion in the repository (a parcel-scale wind exposure is needed).
- Borrowing-sample comparison in storm months: when the same model is fitted with hurricane causes only, the storm-month total is 0.59 and the Spearman of county-months with payments is 0.47. When fitted with the union of weather causes, they are 0.94 and 0.51. Borrowing samples improves both total and ranking.

## Full-sample fitted parameters (`params_full.json`)
Thresholds τ: gust 21.6 m/s, 24h rain 27 mm (at the lower bound p50), ponding 6.6 mm (upper bound p95), wet duration 7.2 h (lower bound).
θ by group (wind/rain/ponding/wet duration): citrus 0.79/0.01/0.12/0, vegetables 0.18/0.36/0.01/0, cotton 0.35/0.19/0.03/0, peanut 0.17/0.19/0.03/0, tobacco 0.09/0.29/0.02/0.
**The wet duration θ is 0 in all groups**: given ponding depth and rainfall, the NWM wet duration provides no further information, which agrees with the 10-01 D-vs-H conclusion. σ=0.166.

## Next steps (the online output does not change)
1. Replace the wind term with a parcel-scale exposure from HURDAT2 wind radii / distance to track, aggregated to county by FSAID area, allowing a convex response (learnable exponent γ). The goal is to fix the 2-fold underestimate of 2022/2024.
2. Change the evaluation metrics to wRMSE, total ratio, decile calibration and storm-month ranking, and drop wMAE-vs-zero.
3. Change the within-county heterogeneity from Gaussian to a Beta mixture as a sensitivity check.
4. The 2017 overestimate needs a check of citrus and vegetables in the Irma month. The deductible inversion may have misread "no claims in some counties" as low d, and the number of insured units should be added as a weight.

Outputs: `policy.json` (including two revisions before fitting), `fit_censored_damage_model.py`, `universe.csv.gz`, `predictions.csv.gz`, `fold_metrics.csv`, `calibration.csv`, `params_full.json`, `summary.json`, `run.log`, `run_discarded_missing_code47.log`.
