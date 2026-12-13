# AM. Physical form of the pure-meteorology hazard H (2026-10-10)

`policy.json` was frozen first (candidates, selection rule). `fit_H.py` → `fit_H_results.json`. `fit_H_extra.py` (the two declared additional candidates) → `fit_H_extra_results.json`. `build_v21_products.py` rebuilds the products.

## Question
The core H of S_storm contains only wind and rain and can be computed for any land. It is the threshold for the linking step of the Agent. Its shape was previously decided by the fit (ρ=1.61, w0 at the lower bound of 10). This item writes down the candidate forms and selects among them with **crop-independent external labels**: StormEvents cyclone county-day detection (AUC) and the UF/IFAS county × event cross-event agreement rate (H only, not multiplied by the crop), then RMA leave-one-year-out and exposure-tier calibration, and NASS citrus. The rain multiplier gets a within-county permutation (60 times).

## Candidates and results

| Candidate | Form | StormEvents AUC | UF/IFAS agreement rate | Helene | RMA storm-month Spearman | Exposure tiers 18–25 / 25–33 / 33–42 / ≥42 | Rain permutation |
|---|---|---|---|---|---|---|---|
| H1 wind only | ((w−w0)+/15)^ρ | 0.970 | 0.689 | 0.45 | 0.361 | 0.96 / 1.27 / 0.84 / 1.04 | — |
| H2 wind × rain (v2 core) | ·e^{a r} | 0.972 | 0.703 | 0.62 | 0.394 | 0.94 / 1.32 / 0.85 / 1.03 | a 0.209, p=0 |
| H3 wind + independent rain exposure | + c(r−r0)+ | 0.921 | 0.703 | 0.61 | 0.407 | 0.88 / 1.40 / 0.86 / 1.02 | c 0.187, p=0 |
| H4 dynamic-pressure law, ρ=2 fixed, w0≥10 | ((w−w0)+/15)²·e^{a r} | 0.972 | 0.697 | 0.54 | 0.386 | 0.70 / 1.13 / 0.82 / 1.10 | a 0.14, p=0 |
| H5 w0=18 fixed | | 0.864 | 0.700 | 0.57 | 0.402 | 0.63 / 1.42 / 0.90 / 0.99 | p=0 |
| H6 cubic (wind power) | ρ=3 | 0.972 | 0.694 | 0.51 | 0.351 | 0.29 / 0.80 / 0.71 / 1.19 | a 0.136, p=0.10 |
| **H4b dynamic-pressure law, w0 free (0,25)** | ((w−4.7)+/15)²·e^{0.22 r} | **0.981** | **0.704** | **0.65** | 0.397 | **0.99 / 1.23 / 0.82 / 1.04** | a 0.224, p=0 |
| H2b ρ and w0 both free (0,25) | ρ→**1.96**, w0 5.2 | 0.981 | 0.704 | 0.65 | 0.394 | 0.98 / 1.32 / 0.83 / 1.03 | a 0.224, p=0 |

## Reading
1. **The data selected the dynamic-pressure law themselves.** With the lower bound on the threshold released, the freely fitted exponent is ρ=1.96, which agrees with the physics of wind load ∝ air density × v². H4b with ρ=2 fixed is best or tied for best on all external metrics, and the calibration of the 25–33 m/s tier comes within 1.25 (1.23) for the first time. The earlier ρ=1.61 was a compromise caused by the threshold being held at 10 m/s.
2. **Rain is a multiplier and not an additive term.** The independent rain exposure H3 is slightly higher inside RMA, but its StormEvents detection drops to 0.921 and the 25–33 tier is 1.40. The multiplier form with a=0.22 stably exceeds the permutation. The rain multiplier of the cubic law (wind power) does not exceed the permutation and the low wind tier is badly underestimated, so it is rejected.
3. **w0 ≈ 4.7 m/s is not a damage threshold.** It is the zero point of the dynamic-pressure law. Damage grows with (w−4.7)² and stays small below 18 m/s (R=0.8 at 18 m/s, 2.3 at 27 m/s, 3.6 at 33 m/s). H5, "damage only at tropical-storm strength and above", is explicitly rejected (detection 0.864, low tier 0.63).

## Final: H and S v2.1

```
H      = ( max(w - 4.68, 0) / 15 )^2 * exp(0.224 * r~)        pure-meteorology hazard
S_g    = 1 - exp( - theta_g * phi_g(t)^0.43 * H )              crop-group loss fraction
```
theta (v2.1 refit) is in `AH_new_S/final_results.json` (the old v2 parameters are kept in `final_params_v2`). The daily products were rebuilt on v2.1 (`AH_new_S/daily_S_storm_2004_2024.npz`, `daily_H_hazard_2004_2024.npz`, the v2 files are kept as `*_v2_superseded`), and the map endpoint reads the new files automatically. The claim-probability calibration table of H, `H_calibration_table_v21.csv`, is for the Agent to set thresholds.

## Addendum (2026-11-06): input products as additive terms, retested on the current index (`fit_H_product_terms.py` → `fit_H_product_terms.json`)

Section U tested six pairwise products as additive terms on the old U1 model, and none improved it. It is now redone on the current index H = ((w−w0)+/15)²·e^{a r̃}: add a term c·P, with P = ∏(z_i)+, where i takes two, three or four of wind, rain, ponding and wet hours (11 combinations), z is the positive part of the county-month value standardized by log1p, and P is normalized by its standard deviation over its positive rows. The fit is joint with w0, a, θ_g, γ. Scoring is the same as in fit_H_remaining (leave-one-year-out storm-month Spearman and total ratio, StormEvents cyclone-day AUC, UF/IFAS agreement rate). c gets 60 within-county permutations. The baseline is the same code with c fixed at 0.

| Additive term P | Leave-one-year-out ρ | Total ratio | AUC | UF/IFAS | c | Permutation p95 | a | 25–33 tier |
|---|---|---|---|---|---|---|---|---|
| Baseline (rain multiplier only) | 0.397 | 1.018 | 0.981 | 0.704 | — | — | 0.221 | 1.24 |
| wind × rain | 0.396 | 1.019 | 0.980 | 0.706 | 0.20 | 0.22 (p 0.10) | 0.150 | 1.24 |
| wind × ponding | 0.396 | 1.011 | 0.980 | 0.706 | 0.40 | 0.18 | 0.101 | 1.25 |
| wind × wet hours | 0.400 | 1.011 | 0.978 | 0.700 | 0.30 | 0.22 | 0.165 | 1.22 |
| rain × ponding | 0.411 | 1.026 | 0.980 | 0.705 | 0.40 | 0.19 | 0.055 | 1.30 |
| rain × wet hours | **0.420** | 1.026 | 0.980 | 0.696 | 0.42 | 0.27 | 0.076 | 1.29 |
| ponding × wet hours | 0.406 | 1.019 | 0.981 | 0.697 | 0.44 | 0.24 | 0.100 | 1.27 |
| wind × rain × ponding | 0.399 | 1.016 | 0.981 | 0.704 | 0.43 | 0.16 | 0.104 | 1.28 |
| wind × rain × wet hours | 0.399 | 1.019 | 0.981 | 0.700 | 0.28 | 0.20 | 0.157 | 1.27 |
| wind × ponding × wet hours | 0.397 | 1.013 | 0.983 | 0.698 | 0.44 | 0.19 | 0.126 | 1.26 |
| rain × ponding × wet hours | 0.407 | 1.025 | 0.981 | 0.697 | 0.37 | 0.18 | 0.109 | 1.29 |
| wind × rain × ponding × wet hours | 0.398 | 1.017 | 0.981 | 0.701 | 0.29 | 0.17 | 0.164 | 1.27 |

Reading:
1. Products that include wind (pairwise, triple, quadruple) give no gain in leave-one-year-out (0.396–0.400 versus 0.397), and AUC and agreement rate stay level or fall slightly.
2. Products of water terms only (rain × ponding, rain × wet hours, ponding × wet hours, and all three) raise the leave-one-year-out Spearman by 0.01–0.02, but the UF/IFAS agreement rate falls (0.696–0.705), the overestimate of the 25–33 tier gets worse (1.27–1.30 versus 1.24), and they absorb the coefficient of the rain multiplier (a 0.055–0.11 versus 0.221). This is the same judgment as AM made for the additive rain term (H3): slightly better inside insurance, worse on the external checks and on calibration, which does not meet the rule "both the event record and the loss record must be better".
3. The within-county permutation is "exceeded" by almost every P, because the product of any quantities that rise together on storm days loses its alignment with storm days once shuffled, so this null has no discriminating power here. The judgment rests on leave-one-year-out and the external scores.
The Result is unchanged: no product term is added and the rain multiplier stays.
