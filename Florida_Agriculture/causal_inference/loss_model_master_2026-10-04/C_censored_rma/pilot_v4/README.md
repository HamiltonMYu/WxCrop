# F-v4: in-field value weight (phenology) (2026-10-04)

**Verdict: ABC (reference), E (fixed weight) and E2 (learnable exponent) all pass all four frozen checks.** The policy did not specify in advance how to choose among the three, so the "E2 is better" below is a comparison made after seeing the results and is not an independent confirmation. Confirmation needs new events that did not take part in development.

| Model | Pooled ratio | Storm-month ratio | 2017 | 2022 | 2024 | Beats zero / beats Tweedie | top decile | Storm-month county-month Spearman |
|---|---|---|---|---|---|---|---|---|
| ABC (v3) | 1.08 | 0.99 | 0.78 | 1.13 | 0.77 | 15 / 18 | 1.09 | 0.32 |
| E: μ × p[g,m] | 1.13 | 1.01 | 0.59 | 1.22 | 0.77 | 15 / 17 | 1.11 | **0.36** |
| E2: μ × p^η, η learned 0.30 | 1.09 | 1.00 | 0.71 | 1.15 | 0.77 | **16 / 18** | 1.08 | 0.35 |

## Weight source
`build_phenology_weights.py` → `phenology_weights.csv`: the "in-field value fraction" is computed from the zonal planting window and days to maturity in `Florida_Agriculture/crop_calendar.json`, held at 1.0 after maturity through the calendar harvest month (revision 1 before fitting. The first version zeroed the harvest month, which was a definition error). It is weighted to the 8 crop groups by RMA insured amount. Perennial groups are constantly 1.
Vegetable group by month: January 0.88, April–May 1.00, July 0.18, August 0.03, **September 0.21, October 0.54**, November 0.82. Peanut 1.0 in September–November, cotton 1.0 in October–November.

## Effect on the motivating errors (vegetables, single month)
| Month | Observed | ABC | E | E2 |
|---|---|---|---|---|
| 2017-09 Irma | $2.0M | $25.1M (12×) | $1.4M (0.66) | $13.7M (6.7×) |
| 2024-10 Milton | $10.8M | $7.5M (0.70) | $9.2M (0.85) | $11.9M (1.10) |
| 2022-09 Ian | $16.8M | $15.3M (0.91) | **$2.8M (0.16)** | $12.4M (0.74) |

The fixed weight E fixes Irma and Milton but cuts the September vegetables of Ian. The calendar says the September in-field value is only 0.21, but Ian made landfall on September 28, large areas of south Florida had been planted since September 15, and the September vegetable payments may include replanting and inability to plant. The learned η=0.30 softens the weights greatly, and all three months fall within 0.7–1.1, but Irma is still overestimated by 6.7 times.
Result: **the phenology direction holds, but the calendar weights are too sharp**. A better approach is to use the daily planting progress within the month and not the monthly mean, and to distinguish "in-field value" from "claimable value" (which includes replanting cost).

## Effect on the totals
The storm-month county-month ranking rises from 0.32 to 0.35–0.36, the largest ranking improvement of this round. The total metrics are basically unchanged. The 2017 total falls to 0.59–0.71 with the vegetable correction because citrus is still underestimated.
Vegetable group parameters under E: θ_w 1.45, θ_r 0.31, θ_rsum_lag1 0.28. The wind weight rises clearly once weighted by in-field value.

## Outputs
`policy_v4.json` (including revision 1), `build_phenology_weights.py`, `phenology_weights.csv`, `phenology_weights_detail.json`, `fit_v4.py`, `predictions_v4.csv.gz`, `fold_metrics_v4.csv`, `summary_v4.json`, `run_v4.log`.
