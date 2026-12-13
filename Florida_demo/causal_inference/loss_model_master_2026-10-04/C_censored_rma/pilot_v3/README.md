# F-v3: insurance reference ratio + shrinkage + non-storm moisture features (2026-10-04)

**Verdict: variants A and ABC both pass all four checks frozen in `policy_v3.json`.** This is the first model to pass in this round. The online map output is still unchanged, and the two corrections listed below are needed before productization.

| Check | A | ABC |
|---|---|---|
| Pooled total ratio ∈ [0.67, 1.5] | 1.10 | 1.08 |
| 2022 and 2024 total ratios ≥ 0.67 | 1.10 / 0.78 | 1.13 / 0.77 |
| wRMSE better than zero in ≥14, better than Tweedie in ≥11 (21 years) | 15 / 16 | 15 / 18 |
| Top decile predicted/observed ∈ [0.7, 1.4] | 1.09 | 1.09 |

## Variants and attribution
| Variant | Change | Pooled ratio | 2017 | 2022 | 2024 | Storm-month county-month Spearman |
|---|---|---|---|---|---|---|
| base (= v2 wind exposure only) | — | 1.09 | 0.81 | 0.91 | 0.67 | 0.30 |
| **A** | Citrus insurance reference ratio R as a multiplier | 1.10 | 0.74 | 1.10 | **0.78** | 0.30 |
| B | Shrinkage λ 1 → 0.1 | 1.09 | 0.80 | 0.92 | 0.67 | 0.30 |
| C | Add monthly rainfall total and previous month rainfall total | NaN in the 2021 fold, not counted | | | | |
| D | Cropland-weighted exposure in place of county p90 (rerun separately) | 1.10 | 0.92 | 0.92 | 0.65 | Beats zero 16/21 |
| **ABC** | A+B+C | 1.08 | 0.78 | 1.13 | **0.77** | **0.32** |

All of the 2024 improvement comes from A. B has no effect. D improves 2017 (0.81→0.92) but lowers 2024 slightly (0.65). It trades off against p90 and did not enter ABC. In ABC, C gives vegetables a previous-month rainfall coefficient (0.13) and raises the storm-month ranking slightly, but it does not capture the non-storm payment of 2024-03.

## Mechanism of variant A
R(county, insurance year) = citrus liability ÷ (all-citrus boxes of the county in the previous season × state-level value per box of that season), all quantities known before the disaster.
Liability-weighted R: about 0.21–0.37 in 2004–2017, 0.55 in 2019, 0.75 in 2022, **1.53 in 2024**, 1.05 in 2025.
With the same county p90 wind exposure of about 50 m/s, the citrus loss cost is 0.16–0.19 in 2004 and 0.44–0.51 in 2017/2022/2024. R explains this drift over time.
The fit gives β = 0.24: the citrus wind load is multiplied by R^0.24. This is not a change in physical damage. It is the result of the insurance reference yield inflating relative to actual output, consistent with the findings of B and G.

## Calibration (ABC, pooled deciles)
Top decile $834M vs $765M (1.09), deciles 7–9 0.86–1.10, deciles 4–6 overestimate by 1.25–1.84, lowest three deciles small amounts. The overall shape is usable, and the middle is still high.

## Remaining error
| Location | Observed | ABC | Note |
|---|---|---|---|
| 2017-09 citrus | $97.5M | $37.1M | R is only 0.30 in the Irma season, so A pushes citrus down instead. The Irma citrus payment is abnormally high relative to the R level of that period, possibly related to a change in insurance payment behavior under HLB from 2017, which the current model cannot express |
| 2017-09 vegetables | $11.0M | $40.2M | Overestimated by nearly 4 times. Vegetables are not yet widely planted in September and the phenology weight is missing |
| 2024-10 vegetables | $62.3M | $24.3M | Underestimated by 2.5 times. Milton falls in the autumn planting period, which is also a phenology problem, in the opposite direction |
| 2024-03 non-storm | $24.0M | $2.5M | Excess water / wind payment in March, monthly rainfall of 76 mm is not extreme. It may be continuous rain in 2024-02/03 plus low temperature, which the current features cannot see |
| 2008 whole year | $4.4M | $52.6M | The storm months predict payments but there are almost none (Fay 2008 and others). The insured crops and the storm footprint do not overlap, or the payments are recorded under other cause codes |

The two opposite-direction errors in vegetables point to the same gap: the county-level in-field vegetable area varies greatly by month, and a monthly phenology or planting progress weight is needed.

## Outputs
`policy_v3.json`, `build_citrus_reference_ratio.py`, `citrus_reference_ratio.csv`, `fit_v3.py`, `summarize_v3.py`, `rerun_D.py`, `universe_v3.csv.gz`, `predictions_v3.csv.gz`, `fold_metrics_v3.csv`, `calibration_v3.csv`, `summary_v3.json`, `run_v3.log` (fit_v3 stopped at the summary step because of the NaN in D, all folds are saved, and the summary is recomputed by summarize_v3).
