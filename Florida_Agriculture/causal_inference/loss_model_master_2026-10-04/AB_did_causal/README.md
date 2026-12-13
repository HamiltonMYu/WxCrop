# AB. Design-based causal tests: two-way fixed-effects DiD / event study / exposure-response (2026-10-08)

`policy.json` is written before the run. `run_did.py` → `panel_county_group_month.csv.gz`, `did_results.json`, `run.log`.

Panel: county × crop group × loss month, 2004–2024, nine states, 344,992 rows, 1,676 units, 3,749 treated county-months (HURDAT p90 wind exposure ≥ 25 m/s). The outcome is the deductible-inverted d (liability-weighted), either the union of weather causes d_w or the hurricane cause only d_h. Fixed effects: county × crop group, state × month. Standard errors are clustered by state × year (189 clusters for nine states, 105 for five states, 21 for Florida). No feature or threshold search.

## 1. Average treatment effect (liability-weighted, d scale)

| Sample | ATT d_w [95% CI] | ATT d_h | Clusters |
|---|---|---|---|
| Nine states | +0.078 [0.057, 0.099] | +0.092 [0.070, 0.115] | 189 |
| Five states FL/GA/NC/SC/AL | +0.078 [0.053, 0.102] | +0.090 [0.066, 0.115] | 105 |
| Florida | +0.133 [0.074, 0.191] | +0.134 [0.071, 0.197] | 21 |

Unweighted results are almost the same (nine states 0.074, Florida 0.106). Reading: in county-months with wind exposure ≥ 25 m/s, the loss rate of insured crops relative to the insurance baseline is 8 percentage points higher on average, and 13 percentage points higher in Florida.

## 2. Parallel trends: event study (d_w, weighted)

| Sample | k=−3 | k=−2 | k=−1 | **k=0** | k=+1 | k=+2 | k=+3 |
|---|---|---|---|---|---|---|---|
| Nine states | +0.002 | +0.005 | −0.003 | **+0.078** | −0.008 | −0.003 | −0.001 |
| Five states | +0.005 | +0.006 | +0.011 | **+0.077** | −0.008 | −0.005 | −0.008 |
| Florida | −0.022 | +0.017 | +0.029 | **+0.133** | −0.036 | +0.004 | +0.002 |

The confidence intervals of all pre-period (k<0) coefficients contain zero (nine states k=−1: [−0.018, 0.012]. Florida k=−1: [−0.022, 0.080]), so parallel trends hold. The effect is concentrated in the storm month with no lag in later months, which agrees with RMA booking by loss month.

## 3. Exposure-response (d_w, reference group: months without a storm)

| Exposure tier m/s | Nine states | Five states | Florida |
|---|---|---|---|
| 0–10 | +0.001 | +0.018 | +0.018 |
| 10–18 | 0.000 | +0.011 | +0.009 |
| 18–25 | +0.038 | +0.051 | +0.029 |
| 25–33 | +0.083 | +0.098 | +0.100 |
| 33–42 | +0.135 | +0.152 | +0.187 |
| ≥42 | +0.209 | +0.247 | +0.264 |

The curve is monotone, zero below 18 m/s, and approximately linear after that. This matches the "threshold + saturation" shape of the U1 formula. The curves of the three samples lie within each other's confidence intervals. This is design-based evidence that the wind response can be shared across states.

## 4. Design effect vs model effect (same panel, same regression, outcome replaced by the model-predicted loss cost)

| Sample | Outcome | Design ATT [CI] | Model-implied ATT | Consistent? |
|---|---|---|---|---|
| Nine states | LC_h | +0.028 [0.017, 0.039] | 0.040 (regional wind model) | Slightly above the CI upper bound, model is 1.44× |
| Five states | LC_h | +0.032 [0.017, 0.047] | 0.039 | Yes |
| Florida | LC_h | +0.058 [0.012, 0.104] | 0.064 | Yes |
| Florida | LC_w | +0.059 [0.010, 0.107] | 0.084 (U1_final) | Yes |

The model overestimate for the nine states comes from TX/LA/MS/VA (the leave-one-state-out in item I already showed 2–13×). Within the five states and Florida, the model effect falls inside the confidence interval of the design effect.

## 5. By crop group (d_w, weighted)

| Crop group | Nine states | Florida |
|---|---|---|
| Citrus | +0.243 [0.120, 0.367] | +0.248 [0.119, 0.377] |
| Cotton | +0.146 [0.112, 0.179] | +0.335 [0.179, 0.490] |
| Peanuts | +0.087 [0.058, 0.117] | +0.144 [0.084, 0.203] |
| Tobacco | +0.116 [0.067, 0.164] | +0.108 [−0.014, 0.230] |
| Grains and oilseeds | +0.049 [0.030, 0.069] | +0.035 [−0.012, 0.082] |
| Vegetables | −0.014 [−0.051, 0.022] | +0.013 [−0.030, 0.056] |
| Sugarcane | −0.007 | −0.034 |
| Other fruit | **−0.094 [−0.133, −0.054]** | +0.023 |

The effects for citrus, cotton, peanuts and tobacco are clear, and Florida has the same sign as the nine states. Vegetables and sugarcane show no detectable effect (vegetables are mostly dollar-amount policies with low insurance take-up, and sugarcane payments are concentrated in a few units). The negative value for "other fruit" in the nine states is an anomaly that needs an explanation. The weather-cause payments of peaches, pecans and blueberries in GA/SC in storm months are lower than predicted by their fixed effects, possibly because harvest had already ended or the payments were booked in a later month. The split by hurricane-cause d_h was not run separately and is listed as to be checked.

## Result
1. The causal effect of hurricane wind exposure on the loss rate of insured crops is identified by design: parallel trends hold, the effect appears only in the storm month, and the exposure-response is monotone.
2. The formula agrees with the design: within the five states and Florida, the average effect implied by the U1 / regional models falls inside the DiD confidence interval. The paper can state "the model-implied treatment effect lies within the design-based confidence interval".
3. DiD answers "whether and how much", and the formula answers "how it varies". The two have separate roles, and DiD introduces no new parameter.

## Addendum (2026-10-09): design-based test of the interaction terms (`interaction/`)
T×Z is added to the Florida panel (Z = single-day heavy rain, monthly total rain, previous-month rain, soil moisture, previous-month number of saturated days, standardized). The confidence intervals of all five interaction coefficients contain zero (0.001–0.015 per standard deviation, against the main effect of 0.08–0.14). Stratification by quantile cannot be interpreted: storm months are almost all wet months, and 568 of the 661 treated units fall in the top tercile of single-day heavy rain, while the low and middle terciles of saturated days contain no treated unit. The result agrees with item U: at county × month resolution the wind effect is additive in moisture. The "dry hurricane" counterfactual hardly exists, so the synergy is not identifiable, and it is not refuted. See `interaction/README.md` for details.

## 6. Interaction terms = effect-modification test (2026-10-09, `run_interactions.py`, `run_interaction_perms.py`, `run_interaction_wind_control.py`)

Question: does the treatment effect of wind vary with rain, ponding and wet duration? Florida county × crop group × month panel (24,304 rows, 664 treated county-months, 21 year clusters), pre-specified: binary modifier variables use the 90th percentile of county-months 2004–2024 (r_max 63 mm, h_max 3.8 mm, wet hours 35 h), and the continuous modifier is z(log1p r_max). The null hypothesis uses within-county permutation (shuffle the modifier variable, keep T unchanged, 200 times).

| Model | Interaction coefficient [clustered CI] | Permutation p | Verdict |
|---|---|---|---|
| T + R + T×R (rain ≥p90) | +0.086 [0.030, 0.143] | 0.21 | Does not exceed permutation |
| T + H + T×H (ponding ≥p90) | +0.085 [0.003, 0.167] | 0.25 | Does not exceed permutation |
| T + D + T×D (wet hours ≥p90) | −0.002 [−0.086, 0.083] | — | None |
| T + zr + T×zr (continuous rain) | +0.105 [0.053, 0.157] | **0.00** (permutation p95 0.036) | Exceeds |
| T×zr after adding continuous wind zw and T×zw | +0.066 [0.030, 0.102] | **0.00** (permutation p95 0.035) | **Still exceeds** |
| Treated county-months only: zw + zr + zw×zr | zw×zr +0.169 [0.110, 0.227] | — | Same direction |

Reading:
1. The interaction terms for binary "heavy rain / heavy ponding" are significant by the standard errors of 21 clusters, but the permutation null shows they cannot be separated from "months with heavy rain are also months with strong wind". The CI with few clusters is too narrow, so the permutation is more credible.
2. **The modifying effect of continuous rainfall is real.** After controlling for continuous wind exposure and its interaction with T, each standard deviation (log scale) of additional rainfall within a hurricane month raises the loss rate by a further 6.6 percentage points, and none of the 200 within-county permutations reached this value. Ponding and wet duration do not have this effect.
3. Difference from item U, where "the six interaction terms do not exceed permutation": the criterion in item U is leave-one-year-out prediction error, while here it is the conditional association within the design. The saturating form d = 1 − exp(−η) of U1 is itself subadditive on the d scale, and each crop group has its own θ and phenology weight, so it may already have absorbed most of the w×r information. There is no contradiction between no gain in prediction and still detectable in the design.
4. Implication for S: keeping the w·r interaction term in S_storm has design-based support, while w·h, w·d and higher-order terms do not. This agrees with the StormEvents fit (the weights of w and r are far larger than those of h and d) and with the RMA ablation.

Limits: Florida has 21 year clusters and 664 treated county-months. This is one positive among four pre-specified tests, with no further search of thresholds or forms. Rainfall correlates with storm translation speed and size, so the "rain" modification may partly proxy the duration of slow, large storms, which this panel cannot distinguish.

## 7. Main effects of ponding h and wet duration d (2026-10-09, `run_main_effects_hd.py` → `main_effects_hd.json`)

Florida panel, outcome d_w, two-way fixed effects, all variables z(log1p), liability-weighted, the permutation null shuffles the target variable within county (200 times). The base model contains continuous wind zw, daily maximum rain zr and monthly total rain zrs.

| Sample | Wind zw | Rain zr | Adding h: coefficient [CI], permutation p | Adding d: coefficient, permutation p |
|---|---|---|---|---|
| All (24,304) | +0.029 | +0.026 | **+0.017 [0.006, 0.028], p=0.00** | +0.006 [−0.001, 0.013], p=0.00. −0.009 when entered with h |
| Non-storm months (23,389) | +0.008 | +0.016 | **+0.005 [0.001, 0.010], p=0.00** | +0.002, p=0.075 |
| Storm months (664) | +0.465 | +0.044 | +0.042 [−0.013, 0.097], p=0.00 (p=0.22 when controlling wind only) | −0.000, p=0.99 |

Reading:
- **h has a statistically reliable main effect of small magnitude.** In the full sample it is +1.7 percentage points per standard deviation, about 60% of wind or rain. In non-storm months it is 1/3 of rain. In storm months it is 1/10 of wind. This does not contradict the item R finding that "removing ponding raises wRMSE by only 1%". The effect exists, but its contribution to prediction error is small.
- **d (7-day cumulative wet hours) has no independent effect.** After controlling for rain it does not exceed permutation in any subsample, and its sign turns negative when entered with h. It is a function of rain and carries no extra information.
- In storm months the effect of h appears only after controlling for rain (p=0.22 when controlling wind only). This shows that h and rain are collinear, and that the design can separate them but only fragilely.

Implication for S: among the four terms of S_storm, w and r are the main terms and have an interaction (§6), h is a small additive term, and d should be removed or merged into rain. The equal-weight four-term product raises the weights of h and d to the same level as w and r, and none of the three lines of evidence (this section, §6, the AA StormEvents fit) supports that.
