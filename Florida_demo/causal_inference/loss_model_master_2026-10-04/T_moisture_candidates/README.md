# T. Moisture candidate variables: AORC temporal structure and NWM 1 km soil moisture (2026-10-05)

`policy.json` is frozen first. Both candidates were done. The model is the v5 baseline without county-mean ponding plus the candidate features, 2004–2022 leave-one-year-out.

## Candidate 1: AORC rainfall temporal structure (county-mean daily rainfall series)
Maximum of 7/14/30-day accumulation, longest run of consecutive rainy days at ≥10 mm and ≥2 mm, number of rainy days at ≥10 mm. 16,698 county-months.
## Candidate 2: NWM retrospective ldasout soil moisture, 1 km, 0–10 cm and 10–40 cm
249 time chunks × 9 tiles × 2 layers streamed, about 6 GB, zero failures. On cropland (FSAID mask blocks aggregated to 1 km): p50/p90 volumetric water content and the area fractions ≥0.36 / ≥0.42. For the month: the maximum and the number of saturated days. 15,343 county-months.

## Results
| Variant | Pooled ratio | wRMSE | Non-storm months predicted / observed | Non-storm months wRMSE / all-zero |
|---|---|---|---|---|
| Baseline (no ponding) | 1.26 | 0.0299 | 353 / 245 | 0.0157 / 0.0155 |
| + AORC temporal structure | 1.26 | 0.0298 | 352 / 245 | **0.0155 / 0.0155** |
| + soil moisture | 1.26 | 0.0300 | 346 / 245 | 0.0157 / 0.0155 |
| + both | 1.26 | 0.0300 | 348 / 245 | 0.0157 / 0.0155 |

Coefficients: vegetables get 0.17 on "longest run of consecutive rainy days ≥10 mm" and 0.08 on "number of rainy days". This is the first time an interpretable excess water term enters the model. The 10–40 cm soil moisture p90 gets 0.05 globally, 0.04 for vegetables and 0.025 for citrus. The direction is right and the magnitude is small. In non-storm months overall, still no variant is clearly better than all-zero.

## The real finding: most of the non-storm-month "overestimate" is the model noise floor
Splitting non-storm months by crop: citrus observed $7M predicted $120M, peanut 30 against 67, while vegetables observed $174M predicted $108M. Citrus is predicted at $120 million in months without any storm. This is not triggered by any feature but is the tail of the Tobit Gaussian latent variable: with μ≈0 a normal with σ=0.15 still has a 0.04% probability of crossing the 50% deductible, and multiplied by the cumulative citrus insured amount of tens of billions this gives hundreds of millions of dollars. Quantified: of the $347.5M predicted in non-storm months, the pure-noise-floor rows with μ≈0 contribute $106M (31%, and the observed in these rows is only $38M). In storm months the noise floor is only 4%. The rest of the non-storm-month overestimate comes from small triggers of low-intensity rainfall features in citrus and peanut (the citrus r_max coefficient is small, but multiplied by the huge insured amount it is still considerable).
So the non-storm-month problem is three things stacked together: the real loss is in vegetables ($174M) and the model gives only $108M. One third of the false prediction comes from the Gaussian distribution assumption. The rest of the false prediction comes from the over-response of citrus and peanut to ordinary rainfall. Changing the moisture variable touches only the first, and touches it lightly.

## Result
1. The AORC consecutive rainy days are an interpretable variable for vegetable excess water loss and are kept. Soil moisture has a consistent but small contribution and can be kept as a sensitivity check.
2. Like surface ponding, NWM soil moisture cannot explain the non-storm-month vegetable loss adequately. The remaining gap more likely lies in "which month the vegetables are in the field" and "multi-week accumulation of excess water loss" and not in moisture itself.
3. The next step should fix the distribution: replace the Gaussian latent variable with a form with zero mass (for example logit or a two-stage "whether above the deductible" form), removing the noise floor of citrus and peanut in calm months. This is a model structure problem with higher priority than changing the dataset again.

Outputs: `policy.json`, `build_aorc_temporal.py`, `county_month_aorc_temporal.csv`, `build_soilm_daily.py`, `masks_1km.npz`, `soilm_daily/`, `county_month_soilm.csv`, `test_moisture.py`, `predictions.csv.gz`, `summary.json`, logs.
