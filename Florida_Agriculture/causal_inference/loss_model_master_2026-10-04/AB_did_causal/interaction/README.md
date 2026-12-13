# Heterogeneous-effect DiD: does the wind effect depend on moisture? (2026-10-09)

Design-based counterpart of the parametric interaction test (`U_zero_inflated/ablate_interactions.py`). `policy.json` written before the run; `run_interaction.py` → `interaction_results.json`, `run.log`. FL panel only (moderators exist only for Florida): county × crop group × loss month, 2004–2024, 24,304 rows, 661 treated county-group-months (p90 dose ≥ 25 m/s), outcome d_w, FE county×group + month, liability weights, clusters state×year (21).

Specs: (a) continuous `d_w ~ T + Z + T·Z`, Z standardized; (b) ATT within terciles of Z (terciles over all FL county-months).

| Moderator | β(T·Z) [95% CI] | ATT, bottom tercile | middle | top |
|---|---|---|---|---|
| r_max | +0.015 [-0.010, +0.040] | +0.065 [-0.02, +0.15] (n=42) | -0.013 [-0.05, +0.02] (n=51) | +0.174 [+0.11, +0.24] (n=568) |
| r_sum | +0.014 [-0.017, +0.045] | +0.045 [+0.03, +0.06] (n=49) | +0.138 [+0.09, +0.19] (n=119) | +0.140 [+0.08, +0.21] (n=493) |
| r_sum_lag1 | -0.004 [-0.031, +0.023] | +0.124 [+0.04, +0.20] (n=85) | +0.214 [+0.05, +0.38] (n=64) | +0.122 [+0.06, +0.18] (n=512) |
| sm1_p90_max | +0.001 [-0.020, +0.021] | +0.012 [-0.02, +0.05] (n=2) | +0.080 [+0.04, +0.12] (n=201) | +0.129 [+0.05, +0.20] (n=307) |
| sat_days_l1 | -0.014 [-0.034, +0.007] | no treated | no treated | +0.105 [+0.06, +0.15] (n=510) |

Reading:
- No interaction coefficient has a CI excluding zero. Point estimates are 0.001–0.015 per SD of the moderator against a main effect of 0.08–0.14: at most a tenth of the wind effect per standard deviation of rain or soil moisture, with the sign undetermined.
- The stratified ATTs are not interpretable as a dose-moderation curve because treatment and moisture are nearly collinear: storm months are wet months. Of 661 treated units, 568 sit in the top r_max tercile, 512 in the top previous-month-rain tercile, 510 in the top saturated-days tercile (bottom and middle terciles empty), and only 2 in the bottom soil-moisture tercile. The r_max bottom-vs-top contrast (+0.07 vs +0.17) rests on 42 treated units and the CIs overlap.
- Conclusion matches U: at county-month resolution the wind effect on insured loss is additive in moisture; the data contain almost no "dry hurricane" counterfactual, so a wind×moisture synergy is unidentified rather than disproved. Regional (9-state) version is not possible without regional rain/soil-moisture inputs.
