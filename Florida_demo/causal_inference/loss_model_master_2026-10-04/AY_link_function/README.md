# AY. Does the bounded curve for the loss fraction matter (post hoc, 2026-11-10)

`link_function_check.py` → `link_function_check.json`, `link_function_check.log`

Question: Equation 6 of the paper takes $S_g=1-e^{-S^*_g}$. The three properties (0–1, monotonic, approaching 1 ever more slowly) do not uniquely determine the exponential form. Here the $S^*_g$ adopted for each hazard is kept (θ_g, φ_g^γ, exponents and modifier terms all unchanged), and only the outer curve is replaced by two other curves that also satisfy f(0)=0, f'(0)=1, f(∞)=1. For each curve all parameters are refitted, leave-one-year-out (2004–2024), and scored with the metrics of each hazard's original fitting script.

| Curve | f(x) |
|---|---|
| exp (adopted) | 1 − e^{−x} |
| hyperbolic | x/(1+x) |
| logistic | tanh(x/2) = 2/(1+e^{−x}) − 1 |

Setup: hurricane = the H4 form of `AW_did_H/run_did_H.py` (w0 free), storm rows w≥18 (1,837/24,053). Freeze = the F_agmean square + cloud cover multiplier of `AO_freeze/fit_prism_line.py`, exposed rows F>0 (5,167/10,099). Dry heat = structure C of `AP_drought_heat/finalize_v3.py` (D_φmean + c·F30, ρ, heat multiplier), 2,027 county × group × season.

## Results (leave-one-year-out Spearman / total ratio)

| Hazard | exp | hyperbolic | logistic |
|---|---|---|---|
| Hurricane storm months | **0.397** / 1.018 | 0.396 / 1.013 | 0.396 / 1.014 |
| Freeze exposed rows | **0.334** / 0.992 | 0.334 / 1.000 | 0.334 / 0.980 |
| Dry heat seasons | **0.577** / 1.053 | 0.580 / 1.051 | 0.575 / 1.052 |

The groups (freeze citrus 0.474/0.473/0.475, vegetables 0.329/0.328/0.329. Dry heat peanut 0.503/0.503/0.502, cotton 0.454/0.458/0.451) are likewise unchanged. The values of θ_g change with the curve (with the same S* the curves have different slopes, for example hurricane cotton 0.116 / 0.235 / 0.156), but the order does not change.

Result: the leave-one-year-out performance of the three curves differs by ≤0.003, and neither the ranking nor the total ratio moves. The result depends on the structure of $S^*_g$ and not on the specific shape of the outer curve. The exponential form is kept because it has a clear reading (each added unit of $S^*_g$ destroys a fixed fraction of the remainder) and the other two curves do not.

The hurricane exp value of 0.397 agrees with the AW/AH record, and the freeze exp value of 0.334 agrees with the 0.335 of `fit_prism_line.json` F_agmean with_tcc (recomputed this time). This shows that the setup reproduces the adopted model.
