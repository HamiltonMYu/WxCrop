# G. Citrus production track: the same exposure, a second independent outcome variable (2026-10-04)

Purpose: use the NASS county-level citrus production panel (`../E_multisource/nass_citrus_county_panel/`) as an outcome not affected by insurance deductibles, to cross-validate the RMA censored d. `policy.json` was frozen before fitting.

## Setup
- Outcome: log change of all-citrus production by county × season, minus the median log change of that county in seasons without a tropical cyclone (removing the HLB trend). d_prod = 1 − exp(y_adj).
- Exposure window: August–November of the season start year. Features = the window maximum of the HURDAT county p90 wind exposure (`../C_censored_rma/pilot_v2/county_month_wind_dose.csv`), AORC 24h rain and NWM ponding. 513 county × seasons in 2005–2025.
- Model: d = 1 − exp(−Σθ s^γ), with the wind term allowing a convex response. Weighted least squares weighted by previous-season production, leave-one-season-out.

## Results
- Full-sample parameters: θ_w 0.52, θ_h 0.08, **θ_r = 0** (rain gives no incremental explanation of citrus production), **γ_w = 1.55** (the convex response is selected by the data).
- Leave-one-season-out Spearman (all 513 rows) 0.40. Production-weighted d by season:

| Season | Storm | Observed d | Predicted d | Within-county Spearman |
|---|---|---|---|---|
| 2005 | Charley/Frances/Jeanne | 0.37 | 0.38 | 0.10 |
| 2006 | Wilma | −0.13 | 0.24 | 0.68 |
| 2018 | Irma | 0.32 | 0.31 | 0.11 |
| 2023 | Ian | 0.57 | 0.43 | 0.56 |
| 2025 | Milton | 0.26 | 0.22 | −0.20 |

The statewide magnitude matches, and the within-county ranking is weak in 2005 and 2018. The overall negative value in 2006 is because the central counties rebounded from the 2004 disaster, and detrending does not handle the base effect of "the previous season itself was a disaster year". This is a known defect.

## Cross-source consistency (core result)
`cross_source_d_rma_vs_d_prod.csv`: 110 county × seasons with both RMA citrus coverage and NASS production in the same county and season, of which 75 have positive payments.
- Spearman between RMA-inverted d and production d: all 0.65, subset with payments 0.61. By season 2005 0.56, 2006 0.43, 2018 0.52, **2023 0.87**.
- **Median d_RMA / d_prod 1.94**. Consistent with the finding of B: insurance liability is built on the reference yield, and the loss rate on the insurance basis is about twice the actual production loss rate.
This is so far the only result in which d is cross-validated by two independent observation processes: direction and ranking agree, and the scale differs by about 2 times and is explainable.

## Limitations
- The citrus-area wind exposure in the 2017, 2019 and 2024 seasons is low. They are labeled hurricane seasons only because there are storms in the state. The production changes in these seasons come from HLB, freeze and rebound, and the model correctly predicts close to 0.
- The production panel is county aggregate and cannot reach the parcel. Detrending uses a single county median and does not model the post-disaster rebound.
- 2022-23 is mixed with the December freeze, so the 0.57 of Ian is an upper bound.
