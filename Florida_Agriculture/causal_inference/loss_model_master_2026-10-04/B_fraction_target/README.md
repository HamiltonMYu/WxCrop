# B. Direction one: change the target from dollars to loss rate d, dollars = V × d

Date: 2026-10-04. This directory holds the definitions and validation table and produces no new dollar total claim.

## Definitions
- **d**: within one event (or one loss month), the fraction lost of the "marketable production value of a crop unit if the event had not occurred", with values in [0,1].
- **V**: the denominator of marketable production value before the event. The source has three layers, each labeled separately: Quick Stats state-level measurements → FCS county-level measured yield × price → FSAID within-county area share (see `../A_county_citrus_anchor/`).
- **Dollar loss** = V × d. The model learns only d. V is provided by the anchor of A or by user-entered values.

## What each of the two components is validated against
| Component | Validation source | Definition | Relation |
|---|---|---|---|
| d | RMA cause-of-loss indemnity ÷ SOB liability = loss cost | Insured subset, deductible included | LC = Σ_k w_k·max(0, d − (1−c_k))/c_k, with c_k the coverage level and w_k the liability share at that level. Zero payment ⇒ d is below the deductible, a left censoring (see `../C_censored_rma/`) |
| V | NASS county-level measured yield × price | Realized production value, no deductible, no insurance choice | Direct comparison, see A |

## Finding of this round: RMA liability is not a subset of V
`county_V_vs_rma_citrus_liability_2024.csv`: the total Florida citrus liability for the 2024 insurance year is $321.2M,
higher than the NASS 2023-24 orange PHD-equivalent production value of $261.5M, and also higher than the all-citrus on-tree production value of $220.0M.
In the main producing counties DeSoto, Highlands, Polk, Hardee and Collier, liability is 1.1–1.6 times the county realized value (orange PHD basis).
The reason is that the coverage amount of the citrus dollar plan is based on the insurance reference yield and price choice, and under HLB and consecutive years of wind damage the reference value is higher than the actual output of the season.

**Implications for modeling**
1. Insurance d (relative to the insurance reference value) ≥ production d (relative to the actual marketable value). Multiplying the RMA-calibrated d directly by the V on the NASS basis systematically overestimates the dollar loss.
   Handling: report two definitions, d_RMA and d_prod, with d_prod = d_RMA × (L/cov)/V_county computable only at county level. The parcel layer shows only d_RMA and says so.
2. Of the 24 citrus counties only 10 have qualifying insured records in 2024 (23 in 2007). Counties such as Charlotte, Manatee and Osceola have no RMA observations, and d in those counties is extrapolated.
3. The PHD basis and the on-tree basis of V differ by 1.6 times. Which one is the "economic loss" depends on the use (farm income → on-tree, industry output → PHD). Both columns are kept.

## Validation table (filled in 2026-10-04)
| Component | Validation | Result |
|---|---|---|
| V (county level) | FCS 2023-24 county-level measured yield × price, conservation county by county | Passed. But FSAID and inventory area differ by >25% in 17/24 counties, and parcel-level V is still an equal area split |
| V vs L | NASS county value vs RMA 2024 citrus liability | Liability is 1.1–1.6 times realized value. d_RMA and d_prod must be kept on separate definitions |
| d (leave-one-year-out) | Censored model vs zero vs Tweedie, 21 folds | Total ratio 1.12 (storm months 0.94). wRMSE better than zero in 15/21 years. Large-event years are underestimated by half. Frozen rules not passed |
| Deductible structure of d | 44% of liability is at 50% coverage | Zero payment can only say d < about 0.5. This is a hard upper limit on the information in the RMA label |

**Result**: separating V and d is feasible in the data. On the V side there is already a county-level measured anchor. On the d side the deductible structure of RMA compresses the identifiable loss rate into the interval above 0.5, and losses below the deductible are not visible in public data.
Therefore the precondition for productizing parcel dollars = V × d is that the d model first corrects the underestimate in large events (see the next steps of F), and the output must be labeled "insurance-equivalent basis".
