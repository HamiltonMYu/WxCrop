# F-v2: HURDAT2 wind exposure + convex response (2026-10-04)

**Verdict: of the four checks frozen in `policy_v2.json`, 3 pass and the model is not passed.** The only failed item is the 2024 total ratio of 0.669 against a threshold of 0.67. The 2022 ratio is fixed from 0.42 in v1 to 0.92. The online map output is unchanged.

| Check | v2_full | Result |
|---|---|---|
| Pooled total ratio ∈ [0.67, 1.5] | 1.10 | Passed |
| 2022 and 2024 total ratios both ≥ 0.67 | 2022 **0.92**, 2024 **0.669** | Not passed (short by 0.001) |
| wRMSE better than zero in ≥14/21 and better than Tweedie in ≥11/21 | 15/21, 17/21 | Passed |
| Top decile predicted/observed ∈ [0.7, 1.4] | 1.08 | Passed |

## What each of the two changes does (ablation)
| Model | Pooled ratio | Storm-month ratio | 2017 | 2022 | 2024 | Beats zero / beats Tweedie (years) |
|---|---|---|---|---|---|---|
| v1 (ERA5 county-mean gust, linear) | 1.12 | 0.94 | 1.95 | 0.42 | 0.50 | 15 / 13 (wRMSE) |
| v2 convex response only (ERA5) | 1.00 | 0.86 | 1.95 | 0.40 | 0.51 | 12 / 13 |
| v2 wind exposure only (HURDAT, γ=1) | 1.09 | 0.96 | 0.81 | 0.91 | 0.67 | 15 / 18 |
| **v2 full** | 1.10 | 0.97 | 0.80 | 0.92 | 0.67 | 15 / 17 |
| Tweedie (same features) | 1.05 | 1.05 | 1.39 | 0.58 | 0.51 | 8 / — |

Result: **all of the improvement comes from the wind exposure**. The convex response was chosen by the data as γ=1.0 on the wind exposure and has no effect. On ERA5 it also repaired no year. The ERA5 gust is entirely replaced (θ=0) in months with a tropical cyclone.

## Wind exposure
`build_hurdat_wind_dose.py`: HURDAT2 hourly interpolated tracks. On the 1 km county grid the sustained wind is interpolated monotonically by quadrant R34/R50/R64 and RMW, the grid point maximum over the storm lifetime is taken, and then the county p90. 98 storms, 6,566 storm × county rows.
Spot checks: Ian in Lee/Charlotte p90 about 67 m/s, Milton in Sarasota 52, Irma in Collier 51, Wilma in Collier 53. The ERA5 county-mean monthly maximum gust in the Ian month is only 37.5.
It also outputs the area mean, the maximum and the FSAID 2023 cropland-weighted mean (static mask, used only as a sensitivity check).

## Where the remaining error is
- **Citrus is still underestimated by half**: 2017-09 citrus observed $97.5M predicted $47.5M. 2024-10 citrus $117.6M predicted $67.9M. The citrus θ_w is already the largest of all groups (0.96), and a wind exposure of 50 m/s gives d≈0.6, while the citrus d inverted from RMA is 0.6–0.8. The cross-validation in G shows that the insurance-basis d is about 2 times the yield-basis d. This gap should be explained by the reference yield structure of the citrus dollar plan and not by wind.
- **Vegetables 2024-10**: observed $62M predicted $23M. Vegetables respond mainly to rain (θ_r 0.35). The county-mean 24h rain of 157 mm in the Milton month is not extreme, but October is the vegetable planting time and the phenology weight is missing.
- **The $24M non-storm payment of 2024-03** is not predicted at all: there is no tropical cyclone in March, and the rainfall is 76 mm. This is a non-hurricane loss under excess water / wind causes, which the current thresholded features cannot see.
- 2017 Irma changes from an overestimate of 1.95 to an underestimate of 0.80: the v1 overestimate came from a mismatch of $51M in vegetables, and v2 corrects vegetables but citrus turns into an underestimate.
- The ablation `v2_convex_only` gives NaN in three folds, 2016, 2019 and 2020 (a numerical problem of ERA5 features + learnable γ). It affects only the ablation column and not the main model.

## Parameters (full sample)
τ: wind exposure 18.4 m/s, rain 27 mm, ponding 6.6 mm. θ_w citrus 0.96, cotton 0.84, peanut 0.39, tobacco 0.34. θ_r vegetables 0.35, tobacco 0.26, peanut 0.17, citrus 0.006. Wet duration is still 0. σ 0.164.

## Outputs
`policy_v2.json`, `build_hurdat_wind_dose.py`, `storm_county_wind_dose.csv`, `county_month_wind_dose.csv`, `wind_dose_summary.json`, `fit_v2.py`, `universe_v2.csv.gz`, `predictions_v2.csv.gz`, `fold_metrics_v2.csv`, `calibration_v2.csv`, `summary_v2.json`, `run_v2.log`.
