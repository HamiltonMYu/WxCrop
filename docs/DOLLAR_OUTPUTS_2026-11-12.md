# Dollar outputs and the scale factor κ (removed from the paper 2026-11-12)

The WxCrop manuscript (Crop-Agent, npj Sustainable Agriculture) no longer describes the dollar outputs or κ in Methods or Table 6. Dollars are not a reported result: the only mention left is one sentence in Discussion giving the order-of-magnitude accuracy and pointing here. This file is the reference the paper points to.

## What the assistant returns on request

- **Insurance-scale dollars.** The expected loss cost under a within-county spread of farm-level damage, `d ~ N(S_g, 0.20^2)`, times the annual liability of the crop group:
  `LC(d) = sum_k w_k * max(0, d - delta_k) / (1 - delta_k)`, with `delta_k` the deductibles held and `w_k` their liability shares (the inversion formula of the paper's Data preparation). The payout-probability `P_g` is **not** applied (S_g is already the unconditional expectation; see AN_assessment README, 2026-11-10/11).
- **Production-scale dollars.** `S_g / kappa` times the expected season value of the crop group, for groups with insured share >= 0.2 (`_STORM_INDEX_MIN_INSURED_SHARE`), with a 95% band from the κ interval.
- Code: `Agents/Geospatial_Loss_Reporting_Agent.py` (`_STORM_INDEX_KAPPA`, `_DOLLAR_CAVEAT`, `assess_storm_risk*`, `assess_freeze_risk`, `assess_drought_risk`).

## κ = 1.65 (95% interval 1.36–2.00)

Insurance-scale damage is about 1.65 times the decline of county production records: the median ratio over 268 county-seasons and county-crop-years (58 of 110 citrus county-seasons, 210 of 10,898 field-crop county-crop-years; FL, GA, AL, SC, NC) with a recorded insurance loss and a production decline above 5%, bootstrap over event years. A wind-only response fitted to the other eight south-eastern states reproduces the hurricane losses of these five within 0.77–1.25. Sources: `docs/INSURANCE_LOSS_MODEL_PAPER_NOTES_2026-10-05.md` (κ section) and `loss_model_master_2026-10-04/N_map_module/README.md`. κ enters nothing else: S_g, the map, the chat table and every validation comparison are on the insurance scale, and the citrus production check is rank-based.

## Accuracy (assessment v4, 2026-11-17, `AN_assessment/dollar_accuracy_v4.json`)

Checked on all 1,188 county-months with H >= 1 (2004–2024) against recorded payouts and against the full retrospective insurance model (`docs/INSURANCE_LOSS_MODEL_PAPER_NOTES_2026-10-05.md`). v4 = after the coverage-share fix below; v3 (2026-11-11) was computed with the stick-breaking table and is kept in `_v4.csv` as `exp_ins_v3`.

| County-months with recorded payout > $100k (n = 215) | Daily estimate v4 | Daily estimate v3 (bug) | Retrospective model |
|---|---|---|---|
| within a factor of 10 | 92% (197/215) | 93% | 92% |
| within a factor of 5 | 80% | 80% | 81% |
| within a factor of 2 | 40% | 40% | 47% |
| median predicted/recorded | 0.75 | 1.05 | 0.95 |
| total predicted/recorded, these 215 rows | 0.76 | 1.06 | 0.99 |
| total predicted/recorded, all 1,188 rows | 0.92 | 1.38 | 1.17 |

Known limitations:
- The daily estimate runs below the large payouts (median 0.75, total 0.76 on the rows above $100k) and slightly below the total over all exposed rows (0.92). The within-factor shares are unchanged by the fix; the fix removed an overstatement that happened to offset this.
- "Moderate events (1 ≤ H < 4) median ratio" (0.47 in v4) is computed on the rows with a recorded payout above $100k and is a selection effect, not a bias estimate; on all moderate rows with a payout the estimate runs high. Do not quote it as a bias.
- Any spread assumption other than the deployed N(S_g, 0.20²) was tested and does not improve these numbers; the separation of small-S months with and without a payout is what P_g reports.

## The four errors of the dollar layer (all fixed)

1. 2026-10-10: annual liability summed over the 12 months of the year.
2. 2026-10-10: S multiplied by liability without the deductible.
3. 2026-10-10: loss cost of the county-mean d, which is zero below the deductible; fixed by the within-county spread N(d, 0.20²) in `_lc_of_d`.
4. 2026-11-17: `coverage_weights_county_year_group.csv` held stick-breaking fractions L_k / sum_{j>=k} L_j (the last non-zero level always 1.0, row sums about 2), and `_lc_of_d` normalised them as if they were shares, which overweighted the low-deductible levels and overstated the loss cost (total 1.38x on all 1,188 rows). The table had no generator in the repository and was keyed by commodity year while the assistant looked it up by calendar year; the liability was a calendar-year mean of monthly values. Replaced by `AN_assessment/coverage_shares_county_group_month.csv.gz` (county x crop group x loss month, liability and liability-weighted shares from the unit table, identical to the fitted panel; `build_coverage_shares_county_group_month.py`), looked up by month (`_liab_shares`, months after 2024-12 use the same month of 2024). The retrospective model never used the table.

## What the paper says now (2026-11-17)

Discussion only: "These records support percentages far better than dollar figures. A dollar conversion was nevertheless built and is given in the code repository (Code availability), where it is checked against recorded payouts: for the 215 county-months with a recorded payout above US$100,000, the estimate fell within a factor of ten of the payout in 92% of cases and within a factor of five in 80%, so it serves as a reference at the level of an order of magnitude." Methods, tables and figures carry no dollar figure.
