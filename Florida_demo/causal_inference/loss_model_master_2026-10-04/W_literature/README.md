# W. Literature comparison: how others model loss with RMA and how it differs from this project's method (2026-10-05)

Subagent web search, all DOIs resolved. Full texts from Wiley/Springer/AMS/MDPI returned 403, so for these the abstract is the basis and is marked as such.

## Label definition (what they use as the outcome)
| Definition | Representative | Granularity |
|---|---|---|
| Loss cost by cause = payment ÷ insured amount | Perry, Yu & Tack 2020 Nat Commun. Aglasan 2024 AJAE. Goodwin 2026 JAAE. Biram 2025 AJAE (uses month of loss, county × month, hurricane DiD). Reyes & Elias 2019 ERL | Mostly county × year, Biram/Reyes county × month |
| Inflation-adjusted payment dollars (all causes) | Diffenbaugh 2021 ERL. Bundy 2022 JAMC. Seamon 2022 EDS (random forest) | County × year |
| Damaged area (determined acres) | Lazin 2021 ERL, 2025 Sci Rep (CNN, flooding, Midwest) | County × month |
| Single-claim severity (positive values only) | Seamon 2026 Agriculture | County × month |
| NASS county yield anomaly | Li 2019 GCB. Kuwayama 2019 AJAE. Bundy 2023 AFM (tropical cyclones) | County × year |
| Forward simulation of the insurance formula (yield distribution → APH threshold → payment) | Tack 2018. ERS ERR-266 2019. Pottinger 2025. Yao 2026 npj NatHaz | State/national |

## Handling of zeros and deductibles
- Drop zero county-years (main model of Diffenbaugh 2021). Linear fixed effects that ignore the boundary (main models of Perry 2020 and Aglasan 2024). Fractional probit (robustness of Aglasan 2024, Goodwin 2026). Log transform with zero handling not stated (Lazin). Model only positive claims (Seamon 2026). Two-stage "first classify whether there is loss, then regress" (Nourali & Shortridge 2026 SERRA) or binarization (Zenodo drought benchmark 2026).
- **None inverts the deductible structure back to a loss rate at county level, and none uses Tobit/censoring to interpret zero payments as "loss below the deductible"**. The deductible appears only in the forward simulation direction.

## Validation design and accuracy
- Econometric papers report coefficients and robustness and do not report prediction accuracy.
- Prediction papers: Seamon 2022 random 10-fold R² 0.49 (county level 0.10–0.94), systematically underestimating large years. Lazin 2021/2025 county-grouped 4-fold + held-out years, relative error ±25% in most counties, RMSE% 35–75%, poor in low-loss states. Zenodo benchmark AUC 0.90–0.95 (occurrence only). Yao 2026 state × year ub-RMSE $54–56/acre.
- Leave-one-year / leave-one-event designs are rare (Lazin, Zenodo), and most use random or county-grouped folds.

## Cross-source consistency
Only Yao 2026 correlates the modeled yield gap with RMA drought payments, at state × year. Li 2019 uses both yield and COL but does not compare them formally. **No paper was found that compares hurricane/excess water loss cost against the NASS yield anomaly of the same event at county level.**

## Implications for this project
1. Label definition: loss cost is the mainstream and agrees with this project. The damaged area was verified in Florida to be only claim breadth (V) and is not adopted.
2. This project has no precedent in three places: deductible mixture inversion + left censoring (the zero inflation of U is a combination of the two-stage idea and censoring, each with precedent but not combined). The cross-source calibration of κ. The quantification of the population mismatch between insured amount and Census value.
3. The accuracy of this project is comparable with the literature: storm-month county-month Spearman 0.46, held-out-year total ratio 0.75–1.31, Michael-GA independent event ranking 0.88. The ±25% relative error of Lazin is on corn and soybean with an insured rate near 100% and mostly county-grouped folds, and cannot be compared directly with the leave-one-year-out in Florida.
4. Can be borrowed: the time-varying hurricane treatment and DiD of Biram 2025 as a causal layer reference. The two-stage form of Nourali & Shortridge, which goes in the same direction as this project's zero inflation. The physical loss / financial loss wording of Yao. The "report held-out high-loss years and low-loss years separately" of Lazin.
5. Points not covered by the literature that can be written into the paper's positioning: county-level censored inversion. The ratio from insurance definition to production definition. The insured rate mismatch of Florida specialty crops.
