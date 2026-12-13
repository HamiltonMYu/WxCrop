# Hazard indices: candidates, priors, tests and decisions

Companion to the "Hazard indices" subsection of the WxCrop paper (Methods, Tables 3–5). Order follows the paper's four questions: (1) inputs, (2) shape of the main input, (3) real damage, (4) further factors. Every row names the prior that put the candidate on the list, the record, the script and result file, the number and the decision.

Scores: AUC = detection of recorded event days (Storm Events, USDM). Concordance = share of county pairs ordered as in the UF/IFAS post-storm loss reports. LOYO = leave-one-year-out Spearman between predicted and recorded damage fraction $d$ on exposed rows of the RMA panel, through $S_g=1-\exp(-\theta_g\varphi_g^\gamma X)$ with $\theta_g$ refitted per candidate; ratio = predicted / recorded total. $p$ = share of within-county permutations (200 unless stated) reaching the observed value.

---

## 1. Hurricane $H=\big((w-w_0)_+/15\big)^2 e^{a\tilde r}$, $w_0=4.73$, $a=0.221$

### 1.1 Inputs

Record: Storm Events tropical-cyclone county-days, Florida 2004–2024, 513,957 county-days, 1,760 positives. `AM_hazard_H/single_factor_auc.py` → `single_factor_auc.json`; `joint_factor_fit.py` → `joint_factor_fit.json`.

| Candidate | Prior | Data | AUC alone | Held-out AUC with wind | Decision |
|---|---|---|---|---|---|
| Wind, county p90 sustained | IPWT (Chen et al. 2019) | HURDAT2 parametric field, 1 km, farmland mask | **0.980** | 0.979 | Main input |
| Rain, daily maximum | IPWT | AORC | 0.871 | 0.968 | To question 4 |
| Ponding depth | IPWT | NWM v3 retrospective, 250 m | 0.838 | 0.983 | To question 4 |
| Wet hours | IPWT | NWM v3 retrospective | 0.729 | 0.982 | To question 4 |
| All four | | | | 0.969 | |

### 1.2 Shape of the main input

Family check (`AM_hazard_H/fit_H_windonly_families.py` → `fit_H_windonly_families.json`): four wind-load families used for vulnerability curves, wind only, each with its free parameters fitted jointly with $\theta_g$, $\gamma$ on the RMA panel.

| Family | Prior | Fitted parameters | AUC | Concordance | LOYO / ratio | Ratio by class 18–25 / 25–33 / 33–42 / ≥42 | Decision |
|---|---|---|---|---|---|---|---|
| Power above threshold $((w-w_0)_+/15)^\rho$ | wind-engineering load | $w_0$ 10.1, $\rho$ 1.79 | 0.970 | 0.689 | 0.361 / 1.02 | 0.97 / 1.28 / 0.82 / 1.04 | **Kept** (physical reading, threshold then fixed by the shapes below) |
| Piecewise linear, knots 18 / 25 / 33 m s$^{-1}$ | earlier U1 form | slopes 1, 0, 0.41 | 0.864 | 0.689 | 0.382 / 0.95 | 0.65 / 1.32 / 0.87 / 1.04 | Rejected (detection, 18–25 class) |
| Logistic $\sigma(k(w-m))-\sigma(-km)$ | S-shaped curve | $m$ 36.3, $k$ 0.16 | 0.980 | 0.689 | 0.365 / 1.01 | 0.87 / 1.30 / 0.94 / 1.02 | Ties; convex over the observed range, no threshold |
| Exponential above threshold $e^{k(w-w_0)_+}-1$ | | $w_0$ 15.3, $k$ 0.027 | 0.915 | 0.689 | 0.364 / 1.03 | 0.98 / 1.32 / 0.83 / 1.02 | Rejected (detection) |

Wind above a threshold $w_0$ to a power $\rho$, divided by 15 m s$^{-1}$; county-month value = 30-day maximum of the daily value. Fit on the RMA panel; scores crop-free and LOYO. `AM_hazard_H/fit_H_windonly_shapes.py` → `fit_H_windonly_shapes.json`.

| Candidate | Prior | Fitted $w_0$, $\rho$ | AUC | Concordance | LOYO / ratio | Ratio by class 18–25 / 25–33 / 33–42 / ≥42 m s$^{-1}$ | Decision |
|---|---|---|---|---|---|---|---|
| $\rho=2$, $w_0$ free | dynamic pressure $\tfrac12\rho_{\rm air}v^2$; threshold free | 7.83, 2 | 0.978 | 0.689 | 0.361 / 1.02 | 0.99 / 1.19 / 0.81 / 1.06 | **Adopted** |
| $\rho=3$, $w_0$ free | wind power $\propto v^3$; threshold free | 0.0, 3 | 0.980 | 0.689 | 0.356 / 0.98 | 0.85 / 1.07 / 0.77 / 1.13 | Under-predicts 18–25 class |
| $\rho$ free, $w_0$ free | free | 10.11, 1.79 | 0.971 | 0.689 | 0.361 / 1.02 | | Supports 2 |
| $\rho=1$, $w_0$ free | linear | 17.57, 1 | 0.871 | 0.689 | 0.379 / 1.00 | | Rejected (detection) |
| $\rho=2$, $w_0=18$ | tropical-storm force (NHC, 17.5 m s$^{-1}$) | 18, 2 | 0.864 | 0.689 | 0.386 / 0.73 | | Rejected (detection, size) |
| $\rho$ free, $w_0=18$ | tropical-storm force; power free | 18, 1.09 | 0.864 | 0.689 | 0.382 / 0.95 | | Rejected |

With rain in place (`fit_H_rain_powers.json`, `fit_H_extra_results.json`): $\rho=3$ → 0.981 / 0.696 / 0.374, ratio 0.95; $\rho=1$ → 0.891 / 0.703 / 0.405; $\rho$ and $w_0$ free → 1.96, 5.2 m s$^{-1}$, 0.981 / 0.704 / 0.394. Multi-start (16 starts, `AP_drought_heat/multistart_audit_H_Fz.py`): one optimum.

### 1.3 Real damage

`AW_did_H/run_did_H.py` → `did_H_results.json`. Florida county × crop group × month, 24,053 rows, two-way fixed effects, 21 year clusters, liability weights. Treatment $H\ge2$, 760 county-months.

| Quantity | Result | Rule |
|---|---|---|
| ATT on $d$ | **+0.165 [0.120, 0.210]** | interval excludes zero |
| Pre-period L−3 / L−2 / L−1 | −0.016 / −0.002 / +0.009 | intervals include zero |
| Dose classes (0,1) / [1,2) / [2,4) / ≥4 | +0.008 / +0.037 / +0.104 / +0.287 | monotone |
| Model-implied ATT | +0.179 [0.145, 0.214] | inside the design interval |

### 1.4 Further factors

Weather modifiers: `AB_did_causal/run_interaction_wind_control.py` → `interaction_wind_control.json`, `run_interaction_wind_control_hd.py` → `interaction_wind_control_hd.json` (model $T+z_w+z_x+T\!\times\!z_w+T\!\times\!z_x$). Multipliers in $H$: `AM_hazard_H/fit_H_remaining.py`, `fit_H_pair_multipliers.py`, `fit_H_all_multipliers.py`. Site factors: folders named.

Multiplier or additive term for rain (`AM_hazard_H/fit_H.py` → `fit_H_results.json`; run on the earlier shape with $\rho$ free and $w_0\ge10$, before the pressure law was fixed). Scores: Storm Events cyclone-day AUC, UF/IFAS concordance, Helene county order, RMA storm-month Spearman in left-out years, calibration ratio predicted/recorded by wind class 18–25 / 25–33 / 33–42 / ≥42 m s$^{-1}$, rain coefficient with its within-county permutation.

| Form | Formula | AUC | UF/IFAS | Helene | LOYO Spearman | Class ratios | Rain coefficient |
|---|---|---|---|---|---|---|---|
| H1 wind only | $((w-w_0)_+/15)^{\rho}$ | 0.970 | 0.689 | 0.45 | 0.361 | 0.96 / 1.27 / 0.84 / 1.04 | — |
| H2 wind × rain (multiplier) | $((w-w_0)_+/15)^{\rho}\,e^{a\tilde r}$ | 0.972 | 0.703 | 0.62 | 0.394 | 0.94 / 1.32 / 0.85 / 1.03 | $a=0.209$, $p<0.005$ |
| H3 wind + rain (additive term) | $((w-w_0)_+/15)^{\rho}+c\,(r-r_0)_+$ | **0.921** | 0.703 | 0.61 | 0.407 | 0.88 / **1.40** / 0.86 / 1.02 | $c=0.187$, $p<0.005$ |

Decision: multiplier. The additive term is slightly higher on the insurance Spearman but loses 0.05 of cyclone-day detection and overpredicts the 25–33 m s$^{-1}$ class by 40 %, so it fails the second-question rule that a shape must do well on both the event record and the loss record. The multiplier also keeps the family of eq. (hazard): $e^{a\tilde r}$ rescales the divisor and leaves the threshold-power form intact. With the pressure law fixed afterwards (H4b), the multiplier gave AUC 0.981, concordance 0.704, LOYO 0.397, $a=0.224$.

| Candidate | Prior, expected sign | Test | Result | Decision |
|---|---|---|---|---|
| Rain × wind | IPWT; wet canopy and loosened soil (+) | DiD interaction, wind controlled | **+0.066 [0.030, 0.102]**, $p<0.005$ (null p95 0.035) | **Adopted, multiplier** |
| | | multiplier $e^{a\tilde r}$, permutation | $a=0.221$ vs null p95 0.098 | |
| | | vs wind alone | concordance 0.689 → 0.704, LOYO 0.361 → 0.397, AUC 0.978 → 0.981 | |
| Rain as added dose | alternative form | `fit_H.py` → `fit_H_results.json` (H3) | AUC 0.921, 25–33 class 1.40 | Rejected form |
| Ponding × wind | IPWT (+) | DiD interaction, wind controlled | +0.024 [−0.006, 0.054], $p=0.35$ | Set aside |
| | | multiplier alone; beside rain | 0.982 / 0.701 / 0.379; 0.982 / 0.701 / 0.381 | |
| | | main effect (`run_main_effects_hd.py`) | +0.017 [0.006, 0.028], $p<0.005$ | |
| Wet hours × wind | IPWT (+) | DiD interaction, wind controlled | −0.023 [−0.053, 0.008], $p=0.80$ | Set aside |
| | | multiplier alone; beside rain | 0.980 / 0.694 / 0.367; 0.981 / 0.704 / 0.396 (coef −0.006) | |
| | | main effect | +0.006, −0.009 with ponding in the model | |
| Rain + ponding + wet hours | | three multipliers | 0.981 / 0.700 / 0.378 | No pair or triple beats rain |

Combinations of the three factors as multipliers of the wind, $H=((w-w_0)_+/15)^2\,e^{a\tilde r+b\tilde h+c\tilde d}$, each refitted with $w_0$, $\theta_g$, $\gamma$ (`AM_hazard_H/fit_H_remaining.py`, `fit_H_pair_multipliers.py`, `fit_H_all_multipliers.py`). Scores: cyclone-day AUC / UF/IFAS concordance / RMA storm-month Spearman in left-out years.

| Multipliers beside the wind | AUC / UF/IFAS / LOYO | Coefficients | Reading |
|---|---|---|---|
| rain | 0.981 / 0.704 / **0.397** | $a=0.221$ | best |
| ponding | 0.982 / 0.701 / 0.379 | 0.138 | |
| wet hours | 0.980 / 0.694 / 0.367 | 0.144 | |
| rain + ponding | 0.982 / 0.701 / 0.381 | 0.036, 0.122 | ponding takes over rain's coefficient, LOYO falls |
| rain + wet hours | 0.981 / 0.704 / 0.396 | 0.224, −0.006 | wet hours contributes nothing |
| ponding + wet hours | 0.981 / 0.699 / 0.377 | 0.202, −0.187 | |
| rain + ponding + wet hours | 0.981 / 0.700 / 0.378 | 0.025, 0.191, −0.186 | |

Pairwise products as additive hazard terms in the earlier loss model U1 (five indicators, 2004–2022, 19 folds; `U_zero_inflated/ablate_interactions.py` → `interaction_summary.json`). Score: weighted RMSE of the loss cost in left-out years (baseline 0.0254), years beating the zero model (14), storm-month Spearman (0.468).

| Added product | wRMSE | Years beating zero | Storm-month Spearman |
|---|---|---|---|
| wind × soil moisture | 0.0260 | 13 | 0.467 |
| wind × previous-month rain | 0.0265 | 13 | 0.465 |
| wind × daily rain | 0.0258 | 13 | 0.465 |
| daily rain × parcel flooding | 0.0268 | 14 | 0.471 |
| daily rain × soil moisture | 0.0253 | 13 | 0.469 |
| monthly rain × soil moisture | 0.0264 | 13 | 0.466 |
| all six | 0.0276 | 12 | 0.462 |
| permuted products (controls) | 0.0252–0.0262 | 14 | 0.463–0.471 |

No product improved on the baseline in left-out years, all six together was worst, and the permuted products scored in the same range as the real ones.

The same question on the deployed index (`AM_hazard_H/fit_H_product_terms.py` → `fit_H_product_terms.json`, 2026-11-06): one additive term $cP$, $P=\prod_{i\in S}(z_i)_+$ over two, three or four of wind, rain, ponding, wet hours, fitted jointly with $w_0$, $a$, $\theta_g$, $\gamma$ beside the rain multiplier. Scores: LOYO storm-month Spearman (baseline 0.397) / UF/IFAS concordance (0.704) / cyclone-day AUC (0.981) / 25–33 m s$^{-1}$ class ratio (1.24); $a$ is the rain multiplier (0.221).

| $P$ | LOYO ρ | Ratio | AUC | UF/IFAS | $c$ | Shuffle p95 | $a$ | $w_0$ | 25–33 class |
|---|---|---|---|---|---|---|---|---|---|
| baseline, rain multiplier only | 0.397 | 1.018 | 0.981 | 0.704 | — | — | 0.221 | 4.73 | 1.24 |
| wind × rain | 0.396 | 1.019 | 0.980 | 0.706 | 0.20 | 0.22 ($p=0.10$) | 0.150 | 7.15 | 1.24 |
| wind × ponding | 0.396 | 1.011 | 0.980 | 0.706 | 0.40 | 0.18 | 0.101 | 7.76 | 1.25 |
| wind × wet hours | 0.400 | 1.011 | 0.978 | 0.700 | 0.30 | 0.22 | 0.165 | 7.94 | 1.22 |
| rain × ponding | 0.411 | 1.026 | 0.980 | 0.705 | 0.40 | 0.19 | 0.055 | 7.23 | 1.30 |
| rain × wet hours | 0.420 | 1.026 | 0.980 | 0.696 | 0.42 | 0.27 | 0.076 | 7.51 | 1.29 |
| ponding × wet hours | 0.406 | 1.019 | 0.981 | 0.697 | 0.44 | 0.24 | 0.100 | 7.13 | 1.27 |
| wind × rain × ponding | 0.399 | 1.016 | 0.981 | 0.704 | 0.43 | 0.16 | 0.104 | 6.45 | 1.28 |
| wind × rain × wet hours | 0.399 | 1.019 | 0.981 | 0.700 | 0.28 | 0.20 | 0.157 | 5.99 | 1.27 |
| wind × ponding × wet hours | 0.397 | 1.013 | 0.983 | 0.698 | 0.44 | 0.19 | 0.126 | 6.53 | 1.26 |
| rain × ponding × wet hours | 0.407 | 1.025 | 0.981 | 0.697 | 0.37 | 0.18 | 0.109 | 6.18 | 1.29 |
| wind × rain × ponding × wet hours | 0.398 | 1.017 | 0.981 | 0.701 | 0.29 | 0.17 | 0.164 | 5.49 | 1.27 |

Decision unchanged: no product term. Products with the wind add nothing; water-only products raise the insurance Spearman by 0.01–0.02 but lower the independent county order and worsen the 25–33 class, and take over the rain multiplier's coefficient, the same trade-off that rejected additive rain (H3).
| NWM water-table depth | flooding variable (+) | `AC_water_table/`, six features | −0.001 to +0.001, $p=0.29$–0.98 | Set aside |
| Measured well anomaly | USGS shallow wells, 13 counties (+) | `AD_usgs_wells/` | +0.0078 [0.002, 0.014], $p<0.005$; storm months +0.083; wind × wells +0.068, $p=0.015$ | Observation layer |
| Rain-driven water-table proxy | reservoir calibrated on wells (+) | `AE_bucket_proxy/` | main +0.0070, $p<0.005$; wind × proxy −0.036, $p=0.23$; statewide −0.036, $p=0.025$ (sign opposite) | Set aside |
| Wind duration ≥18 / ≥25 m s$^{-1}$ | HURDAT2 hours (+) | `AF_wind_duration/`, peak wind controlled by relu(18/25/33) | +0.002 [−0.005, 0.009]; −0.014 [−0.021, −0.007] | Set aside |
| Soil drainage class, shallow water table | SSURGO (+) | `AG_drainage_interval/` | × rain −0.003, $p=0.27$; × proxy −0.008, $p<0.005$, sign opposite; × wind −0.003, $p=0.98$ | Set aside |
| Interval since previous storm | (+) | `AG_drainage_interval/` | 30 d +0.064, $p=0.63$; 60 d +0.021, $p=0.87$; count −0.008, $p=0.93$ | Set aside |
| Citrus tree age | (+) | `AK_tree_age/`, 13 % of groves | mean age +0.058, $p=0.42$; old share −0.020, $p=1.0$; young share −0.057, $p=0.045$ | Set aside |

Tiers 1 / 2 / 4: `AM_hazard_H/H_calibration_table_v21.csv`.

---

## 2. Freeze $F_z=\bar F^{\,2} e^{c z_{\rm cloud}}$, $\bar F=\tfrac1N\sum_k (T_{d,k}-T_{\min,k})_+$, $c=-0.243$

### 2.1 Inputs

Record: Storm Events Frost/Freeze county-days, Florida 2004–2024 (night d−1 or d). `AO_freeze/single_factor_auc_freeze.py` → `single_factor_auc_freeze.json`. Each quantity oriented so that larger = more freeze-like under its prior.

| Candidate | Prior | Data | AUC alone | Decision |
|---|---|---|---|---|
| Night minimum temperature (coldness), coldest cell | defines a freeze | ERA5; PRISM | **0.975**; 0.958 | Main input |
| Depth below county 5th-percentile design temperature, farmland mean | deployed form of the main input | PRISM | 0.987 | Question 2 |
| Freezing degree-hours below 0 °C; hours ≤0 °C | duration | ERA5 | 0.871; 0.871 | Question 2 (shape variants) |
| Previous-day maximum (cold day before) | advective freeze | ERA5 | 0.953 | To question 4 |
| Clear sky (1 − cloud cover) | radiative freeze | ERA5 | 0.846 | To question 4 |
| Chill hours in previous 30 days | acclimation | ERA5 | 0.839 | To question 4 |
| Night 10 m wind | advective freeze | ERA5 | 0.681 | To question 4 |
| Dry soil (−soil water anomaly) | | ERA5 | 0.535 | To question 4 |
| Warm previous 14 days | de-hardening | ERA5 | 0.067 (cold fortnight detects at 0.933) | To question 4 |

### 2.2 Shape of the main input

Record: Storm Events Frost/Freeze county-days; RMA freeze-cause winter panel (fit, LOYO); 15 event-level loss totals for the power. `AO_freeze/select_F.py` → `select_F_results.json`, `select_F_anomaly.py` → `select_F_anomaly.json`, `fit_convex_F.py` → `fit_convex_F.json`, `test_v3_candidates.py` → `test_v3_candidates.json`, `fit_prism_line.py` → `fit_prism_line.json`.

| Candidate | Prior | AUC freeze days | RMA LOYO citrus ρ / ratio | Decision |
|---|---|---|---|---|
| Depth below 0 °C, coldest ERA5 cell | freezing point | 0.870 | 0.39 / 0.87 | Rejected |
| Depth below −2 °C | citrus damage threshold | 0.731 | | Rejected |
| Depth below 0 °C, area mean | aggregation variant | 0.776 | | Rejected |
| Freezing degree-hours below 0 / −2 °C | degree-hour dose | 0.871 / 0.731 | | Rejected |
| Depth × hours ≤0 °C | duration | 0.871 | | Rejected |
| Depth below county design temperature, 1st / 2nd / 5th percentile | engineering design value; percentile free | 0.873 / 0.935 / **0.981** | 0.42 / 0.84; 0.48 / 1.00; 0.44 / 1.23 (vegetables 0.29 / 1.02) | **5th percentile** |
| Design-temperature depth × hours ≤0 °C | duration | 0.934 | 0.56 / 0.84 (vegetables 0.03 / 0.42) | Rejected |
| Power: $F$ / $F^2$ / logistic | free | 15-event Spearman 0.73 / 0.73; big-event ratio 0.72 / **0.95**; dynamic range 4× / 11× | 0.44 / 0.47 | **$F^2$** (free $\rho$ = 2.0) |
| Window: month maximum / multi-night sum | one night; accumulation | exposed-row LOYO 0.369 / 0.394 (+0.025, rule +0.03; other fruit falls) | | Month maximum |
| Aggregation on ERA5: coldest cell / farmland max / farmland sum / × exposure share | | 0.369 / 0.338 / 0.362 / 0.369 | | Coldest cell |
| Source: ERA5 / PRISM | FAWN station check: cold-night bias +1.9 / +0.5 °C | | | PRISM |
| Aggregation on PRISM: coldest / farmland coldest / farmland-weighted mean / coldest × exposure share | choose by AUC unless citrus falls >0.02 | 0.986 / 0.988 / **0.991** / 0.990 | citrus 0.487 / 0.480 / 0.471 / 0.465; vegetables 0.295 / 0.301 / **0.329** / 0.331 | **Farmland-weighted mean** |

### 2.3 Real damage

`AP_drought_heat/did_freeze_drought.py` → `did_freeze_drought.json`. Florida winters, county × crop group × month, 10,099 rows, month fixed effects, 21 clusters. Treatment $F_z\ge4.8$ °C-equivalent.

| Quantity | Result | Rule |
|---|---|---|
| ATT on $d$ | **+0.046 [0.009, 0.083]** | interval excludes zero |
| Pre-period L−3 / L−2 / L−1 | −0.008 / +0.001 / +0.003 | intervals include zero |
| Dose classes (0,1.3) / [1.3,3) / [3,4.8) / [4.8,6.2) / [6.2,9) | −0.001 / +0.008 / +0.024 / +0.061 / +0.087 | monotone |
| Model-implied ATT | +0.053 [0.034, 0.072] | inside the design interval |
| Months with treated and control counties together | 19 of 20 | |

### 2.4 Further factors

Multipliers $e^{cz}$ on $F^2$, expected sign in `AO_freeze/policy_v4.json`, `policy_v5.json`; PRISM values from `perm200_fit_prism_line.json` (paper), ERA5 values from `test_v4_type.json`, `test_v5.json`. $^\dagger$ = hourly fields, ERA5 index only.

| Candidate | Prior, expected sign | Coefficient, $p$ (PRISM) | Coefficient, $p$ (ERA5) | LOYO exposed-row ρ (base 0.368) | Decision |
|---|---|---|---|---|---|
| Night cloud cover | radiative cooling on clear nights (−) | **−0.243, $p<0.005$** (null p95 0.102) | −0.445, $p<0.005$ | 0.372, citrus 0.503 | **Adopted** |
| Freezing degree-hours below cell design temperature$^\dagger$ | depth × duration (+) | | +0.24, $p<0.005$ | 0.369; ρ(F, DH) = 0.82 | Verified, not deployed |
| Within-event Σ degree-hours$^\dagger$ | (+) | | +0.22, $p<0.005$ | 0.365 | Not deployed |
| Night 10 m wind | advective freeze (+) | −0.262, $p<0.005$, sign opposite | −0.32, $p<0.005$ | 0.373 | Set aside |
| Daily maximum gust$^\dagger$ | (+) | | −0.19, $p=0.05$, sign opposite | 0.371 | Set aside |
| Previous 14-day warmth | de-hardening (+) | −0.110, $p=0.17$, sign opposite | −0.13, $p<0.005$ | 0.371 | Set aside |
| Previous-day maximum$^\dagger$ | cold day = advective (−) | | −0.11, $p=0.21$ | 0.370 | Set aside |
| Dew-point depression$^\dagger$ | irrigation protection on dry nights (−) | | −0.13, $p=0.18$ | 0.366 | Set aside |
| Previous 30-day chill$^\dagger$ | acclimation (−) | | +0.10, $p=0.53$ | 0.365 | Set aside |
| Soil water anomaly | wet soil releases heat (−) | −0.02, $p=0.90$ | +0.05, $p=0.38$; radiative nights +0.22, $p=0.03$, sign opposite | 0.368 | Set aside |
| Rain-driven water-table proxy | (−) | | −0.07, $p=0.37$ | 0.367 | Set aside |

Design test on $\hat\eta$ (post hoc, 2026-11-05; `AP_drought_heat/did_factor_eta.py` → `did_factor_eta.json`; $d=\alpha_{cg}+\lambda_t+\beta T+\gamma z^m+\theta Tz^m+\delta z^x+\eta Tz^x+\varepsilon$, $T=\mathbf 1[F_z\ge4.8]$, $z^m=z(F)$, 200 within-county shuffles). Run for all three hazards so that they share one methodology. For this line the pre-registered gate was the multiplier test above, and the design test followed it.

| Factor | Expected sign | $\hat\eta$ [95 % cluster interval] | Shuffle 95th pct. | $p$ | Reading |
|---|---|---|---|---|---|
| Night cloud cover (adopted) | − | **−0.027 [−0.067, +0.014]** | 0.024 | **0.03** | sign and permutation pass, interval includes zero |
| Night 10 m wind | − | +0.001 [−0.015, +0.016] | 0.019 | 0.93 | none |
| Previous 14-day warmth | + | +0.021 [+0.000, +0.041] | 0.034 | 0.35 | interval just excludes zero, permutation fails |
| Soil water anomaly | − | −0.052 [−0.073, −0.030] | 0.054 | 0.07 | sign and interval pass, permutation marginal |

Tiers 1.3 / 4.8 / 6.2 °C-equivalent: `AO_freeze/Fz_calibration_table_v6.csv`.

---

## 3. Dry heat $D_z=\big(\mathrm{SPEI}_{120}^{+}+c\,\mathrm{SPEI}_{30}^{+}\big) e^{c_2 z_{\rm heat}}$, $c=0.80$, $c_2=0.117$

### 3.1 Inputs

Record: USDM county-weeks 2004–2026, label = at least half the county in D2 or worse. `AP_drought_heat/single_factor_auc_drought.py` → `single_factor_auc_drought.json` (quantities standardised by county × calendar month); `select_D.py` → `select_D_results.json` for the combined forms.

| Candidate | Prior | Window | AUC severe drought | Spearman with DSCI | Decision |
|---|---|---|---|---|---|
| SPEI (P − PET standardised) | Vicente-Serrano et al. 2010 | 120 / 90 / 30 d | **0.876** / 0.847 / 0.708 | **0.658** / 0.650 / 0.404 | Main input |
| SPI (P only) | McKee et al. 1993 | 90 / 30 d | 0.826 / 0.682 | 0.620 / 0.372 | Rejected |
| Raw z-score of cumulative PET − P | bucket deficit | 90 / 30 d | 0.795 / 0.688 | 0.513 / 0.357 | Rejected |
| Vapour-pressure deficit | atmospheric demand | 120 / 90 / 30 d | 0.816 / 0.811 / 0.771 | 0.489 / 0.506 / 0.465 | To question 4 |
| Heat degree-days >32 °C | heat stress | 120 / 90 / 30 d | 0.690 / 0.687 / 0.700 | 0.255 / 0.268 / 0.280 | To question 4 |
| Deficit × heat; × VPD; + heat | combined forms | 90 d | 0.80 / 0.81 / 0.76 | 0.52 | To question 4 |

### 3.2 Shape of the main input

`select_D.py`; `fit_D_season.py` → `fit_D_season_spei120.json` (and `_spei60`, `_spei90`).

| Candidate | Prior | Record | Result | Decision |
|---|---|---|---|---|
| Window 30 / 60 / 90 / 120 / 180 / 270 d | SPEI standard timescales | USDM AUC; DSCI Spearman | 0.708 / 0.807 / 0.847 / **0.876** / 0.889 / 0.848; 0.40 / 0.58 / 0.65 / **0.658** / 0.62 / 0.54 | **120 d** |
| Threshold | SPEI zero, deficit side | | positive part | Fixed |
| Power $\rho$ on the season index | free | RMA season panel LOYO | 0.60 (slow deficit alone), 0.46 (with flash term) | Fitted |
| Season aggregation: max / mean / phenology-weighted mean | crop layer | RMA season panel LOYO, exposed rows | 0.49 / 0.52 / **0.545** | Phenology-weighted mean, crop layer only |
| Crop-layer window 60 / 90 / 120 d | | LOYO | 0.564 / 0.551 / 0.545 | 120 d kept (within 0.02) |

### 3.3 Real damage

`AP_drought_heat/did_freeze_drought.py` → `did_freeze_drought.json`. Insured field crops, county × crop group × season, 1,125 rows, year fixed effects, 21 clusters. Treatment season index ≥1.68.

| Quantity | Result | Rule |
|---|---|---|
| ATT on $d$ | +0.028 [−0.009, 0.066] | |
| Dose classes p25–50 / p50–75 / p75–90 / >p90 | +0.008 / +0.051 / +0.064 / **+0.112 [0.043, 0.181]** | monotone |
| Model-implied ATT | +0.054 [0.036, 0.072] | inside the design interval |
| Within-season share of treatment variance | 0.35 (12 of 15 treated seasons mixed) | |

### 3.4 Further factors

Expected signs in `AP_drought_heat/policy.json`. `test_flash.py` → `test_flash.json`, `structure_test.py` → `structure_test.json`, `finalize_v3.py` → `finalize_v3.json`, `perm200_finalize_v3.py` → `perm200_finalize_v3.json`, `multistart_v4.py` → `multistart_v4.json`, `test_bucket_stage.py`.

| Candidate | Prior, expected sign | Test | Result | Decision |
|---|---|---|---|---|
| Flash-drought term, 30-day deficit | 2023 payouts with SPEI-120 = 0 (+) | added dose (structure C); multiplier; both as multipliers (A) | share $c=0.80$ vs null p95 0.187; LOYO 0.545 → **0.577**, peanut 0.34 → 0.50, cotton 0.30 → 0.46; multiplier +0.242 vs 0.082; A degenerates to $\rho=0.07$ | **Adopted, added to the dose** |
| Heat (degree-days >32 °C, 30 d) × deficit | atmospheric demand (+) | multiplier on slow + flash dose | **0.117 vs null p95 0.072**; monthly alone +0.10, $p=0.03$; season on slow dose alone −0.003, $p=0.93$ | **Adopted, multiplier** |
| VPD × deficit | (+) | multiplier | +0.06, $p=0.10$ monthly; 0.00 season; ρ(VPD, heat) = 0.62 | Set aside |
| Antecedent 90-day rain × deficit | carry-over (−) | multiplier | SPEI-60 −0.35, $p<0.005$; SPEI-120 +0.10, $p=0.49$ | Set aside |
| Irrigated share (FSAID) × deficit | buffering (−) | multiplier | −0.15, $p=0.53$ monthly; −0.08, $p=0.49$ season; LOYO 0.545 → 0.557 | Set aside |
| Non-irrigated share (RMA practice) × deficit | (−) | multiplier, 24 starts | global optimum −0.08, sign opposite, LOYO 0.589 (single start +0.28, local) | Set aside |
| Soil available water capacity × deficit | buffering (−) | multiplier | +0.10, sign opposite | Set aside |
| SSURGO bucket balance instead of SPEI; flowering-window deficit | | LOYO | 0.580; 0.575–0.584 | Not adopted |

Design test on $\hat\eta$ (post hoc, 2026-11-05; same script; season rows of field crops, $T=\mathbf 1[D_{z,\rm season}\ge1.68]$, $z^m=z(\text{slow deficit})$, 200 shuffles within county, across counties for the static irrigated share). Run for all three hazards so that they share one methodology. For this line the pre-registered gate was the multiplier test above, and the design test followed it.

| Factor | Expected sign | $\hat\eta$ [95 % cluster interval] | Shuffle 95th pct. | $p$ | Reading |
|---|---|---|---|---|---|
| Heat (adopted multiplier) | + | **+0.032 [−0.008, +0.072]** | 0.018 | **0.00** | sign and permutation pass, interval includes zero |
| Flash-drought term (adopted additive term) | + | +0.007 [−0.033, +0.048] | 0.014 | 0.34 | no amplification; as a main effect $\delta=+0.021$ [−0.006, +0.047] |
| VPD | + | +0.009 [−0.012, +0.029] | 0.017 | 0.35 | none |
| Irrigated share (FSAID, static) | − | **−0.031 [−0.057, −0.006]** | 0.019 | **0.00** | all three pass; index kept weather-only, recorded for the crop layer |

Tiers 1.34 / 1.77 / 2.78 on the season-to-date index: `AP_drought_heat/gate_season_v2.py`.
