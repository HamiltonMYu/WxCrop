# Z_periphery_fix: pre-registered batch for the 20–25 m/s under-prediction (2026-10-06)

Policy in `policy.json` (written before any fit). Base: U1+H1 (map run censored_rma_v6), LOYO 2004–2024, 21 folds. Earlier attempt (2026-10-05, `Y_tail_fix/fit_periphery.py`): tropical-storm-force extent fraction, no effect beyond permutation.

| Candidate | What | Data |
|---|---|---|
| P1_group_tau | per-crop-group hazard thresholds τ[g,k] (ridge on deviations) | none new |
| P2_duration | h18_p90: county p90 of hours ≥ 18 m/s per 1 km cell, same HURDAT2 hourly field (`build_wind_duration.py`) | `county_month_wind_duration.csv` |
| P3_rain_spatial | r50_max (county mean of daily rain on cells ≥ 50 mm, month max), r_bmax (max daily rain over ~25 km blocks holding ≥ 5% of county, month max), from the cached reviewed AORC daily grids (`build_rain_spatial.py`) | `county_month_rain_spatial.csv` |

Acceptance (pre-registered): 20–25 m/s band ratio moves toward 1 from 0.774 beyond the permutation spread; Irma ratio rises; pooled, non-storm, years-beat-zero and storm Spearman not worse; new-feature θ > 0 in some group.

| Variant | pooled | non-storm | storm ρ | within 2× | under >3× | 20–25 m/s | Charley | Irma | Michael | Ian | Milton |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 (v6) | 1.226 | 1.381 | 0.461 | 0.427 | 54 | 0.774 | 0.686 | 0.616 | 0.502 | 1.041 | 1.024 |
| P1_group_tau | 1.220 | 1.382 | 0.463 | 0.420 | 53 | 0.796 | 0.682 | 0.611 | 0.500 | 1.002 | 1.026 |
| P2_duration | 1.230 | 1.384 | 0.462 | 0.427 | 55 | 0.762 | 0.674 | 0.636 | 0.503 | 1.042 | 1.024 |
| P2 perm 1 / 2 | 1.224 / 1.223 | 1.390 / 1.394 | 0.464 / 0.463 | 0.427 / 0.420 | 54 / 55 | 0.759 / 0.757 | 0.674 / 0.675 | 0.612 / 0.590 | 0.497 / 0.503 | 1.043 / 1.040 | 1.026 / 1.025 |
| P3_rain_spatial | 1.235 | 1.398 | 0.464 | 0.420 | 54 | 0.772 | 0.683 | 0.595 | 0.507 | 1.046 | 1.027 |
| P3 perm 1 / 2 | 1.222 / 1.228 | 1.436 / 1.447 | 0.471 / 0.473 | 0.397 / 0.412 | 53 / 54 | 0.746 / 0.746 | 0.650 / 0.653 | 0.586 / 0.605 | 0.490 / 0.501 | 1.019 / 1.039 | 1.020 / 1.022 |

Outcome: **none passes.**
- P1: band 0.774 → 0.796 but Irma falls (0.616 → 0.611) and Ian drops to 1.00. The full-sample fit puts every group's wind threshold at 21.2–22.1 m/s with group deviations ≈ 0 (ridge), i.e. the data do not identify crop-specific thresholds; the shared threshold merely moved to another local optimum (H1: 13.6 m/s). The candidate is structurally available but unsupported.
- P2: duration θ = 0 in all groups in the full fit; LOYO metrics inside the permutation spread. Hours ≥ 18 m/s is collinear with the peak dose in this storm set (Irma's long duration does not separate from its dose).
- P3: band 0.772 (no change), Irma 0.595 (worse); θ small and positive for vegetables on r_bmax (0.098) and grain on r50_max (0.147), but the non-storm ratio rises 1.381 → 1.398 and permutations (0.746) bracket the band metric. Within-county rain extremes add noise, not signal, at this label resolution.

Data note: r_bmax = 1,089 mm on 2024-06 Broward (June 11–13 2024 South Florida rain; AORC 2024 extension looks high that day). Non-storm month, minimal insured exposure; the county-mean r_max already carries this day. Not corrected to keep the pre-registered run intact.

Decision: periphery under-prediction (county-months at 10–25 m/s p90 dose, mostly citrus/vegetable claims in large-storm months, plus non-TC excess-moisture months) is recorded as a limitation of the available exposure data and of county-month label resolution. Map stays censored_rma_v6. Selection-count note for the paper: this batch adds four more tested variants (cumulative ≈ 25 frozen-policy variants across R, S, T, U, Y, Z).
