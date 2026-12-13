# AU · Initial value of annual crops written into the model and the map (2026-10-19)

Follows `AQ_initial_value/` (public data and trials). User decision (2026-10-19): adopt the initial value in its **max form** and write it into the three hazard lines and the map.

## Definition

- Phenology weight of an annual crop: **φ = max(progress, s·1[in field])**, where progress = days after planting / days to maturity, 1 in the harvest period, and in field = 0 to maturity + 21 days after planting. s = the share of the season's total cost that is the establishment cost already sunk on the planting day (`Florida_Agriculture/crop_initial_value.csv`, 15 calendar keys, UF/IFAS and UGA enterprise budgets. Soybean, small grains and sorghum take field corn as proxy, tobacco takes transplanted vegetables, and snap beans take direct-seeded vegetables, all marked as proxies).
- Perennial φ ≡ 1 is unchanged, and the map perennial v = f + (1 − f)·p is unchanged.
- Map annual: v = max(p, s) (when a crop is in the field), otherwise v = p. The aggregated vegetable class is handled member crop by member crop. `/v1/crop/value_age` additionally returns `establishment_share`.

Why max and not addition: addition, s + (1 − s)·d, raises the whole season curve and flattens the gap between early and late season. In the AQ trial drought-heat peanut/cotton each fell by 0.04. Max changes only the first weeks after planting.

## Implementation

| Step | File | Change |
|---|---|---|
| Phenology tables | `C_censored_rma/pilot_v4/build_phenology_weights.py`, `pilot_v5/build_daily_phenology.py` | In-field floor added by region and by planting cohort. `PHI0_OFF=1` reproduces the old table (regression check: the old table is identical value by value, and the storm-day table agrees completely with the 6,714 rows of the U1 panel) |
| Hurricane panel | `AH_new_S/fit_new_S.py` | Storm-day φ now reads the current `phenology_stormday_weights.csv` (U1 column as fallback) |
| Hurricane product | `AM_hazard_H/build_v21_products.py` | Full-sample refit of θ, γ, a, w0, and rebuild of `daily_S_storm` / `daily_H`. Old parameters saved as `final_params_v21_pre_AU` |
| Claim layer | `AN_assessment/fit_kappa_claim.py` | φ as above |
| HRRR degraded parameters | `AI_hrrr_qm/hrrr_refit_S.py` | Rerun → `hrrr_params_v21.json` |
| Freeze | `AO_freeze/build_prism_product.py` | Winter panel φ recomputed from the new monthly table. Old parameters saved as `params_v6_pre_AU` |
| Drought-heat | `AP_drought_heat/fit_D_season.py spei120` → `finalize_v3.py` | Season panel D_φmean recomputed, structure C refit (including 2×100 permutations), daily product rebuilt. Old parameters in `pre_phi0_backup/` |
| Runtime | `Agents/Geospatial_Loss_Reporting_Agent.py` etc. | No code change, reads the new tables and new parameters. The `runtime/county_daily*` caches were cleared |

All products from before the change are in `pre_phi0_backup/`. Logs are in `logs/`.

Note: `fit_D_season.py` rewrites `fit_D_season_spei120.json` from scratch and drops `gate`, `gate_season` (the pure-meteorology threshold tables, needed at runtime) and the v1/v2/v4 history keys. This time they were merged back from the backup (the `_pre_AU` keys also follow the backup). Back up that file before rerunning the drought-heat line.

## Phenology table changes (representative days)

| Group | Early after planting | Old | New |
|---|---|---|---|
| Peanut | doy 120 | 0.129 | 0.240 |
| Cotton | doy 120 | 0.078 | 0.220 |
| Grain and oilseed | doy 60 | 0.054 | 0.186 |
| Vegetables | doy 244 (September, day 1) | 0.080 | 0.190 |

Maturity and harvest periods are unchanged. Storm-day φ changes in 16% of county-months (largest +0.10).

## Parameters and checks (full-sample refit. LOYO is the value of the AQ trial B max version, same panel and same form)

| Line | Quantity | Before | After |
|---|---|---|---|
| Hurricane | γ | 0.43 | 0.453 |
| Hurricane | a_rain / w0 | 0.225 / 4.68 | 0.221 / 4.73 |
| Hurricane | θ (citrus/cotton/peanut/vegetables) | 0.0632 / 0.1141 / 0.0501 / 0.0656 | 0.0638 / 0.1158 / 0.0506 / 0.0658 |
| Hurricane | Storm-month LOYO Spearman | 0.405 | 0.405 |
| Hurricane claim layer | LOYO Brier (H ≥ 1) | 0.177 vs 0.223 | 0.1774 vs 0.2235 |
| Hurricane external | UF/IFAS cross-event agreement rate (sampled days) | 0.703 | 0.703 |
| Hurricane external | NASS citrus 2017+ Spearman (sampled days) | 0.753 | 0.753 |
| Hurricane external | UF/IFAS agreement rate over all pairs (all days) | — | 0.659 (old S 0.499) |
| HRRR degraded | γ / a / w0; LOYO | 0.758 / 0.487 / 3.90; 0.396 | 0.778 / 0.483 / 3.88; 0.398 |
| Freeze | γ / c_TCC | 2.587 / −0.242 | 2.485 / −0.243 |
| Freeze | θ vegetables / grain and oilseed | 0.01113 / 0.3154 | 0.01071 / 0.2346 |
| Freeze | Exposed-row LOYO Spearman | 0.335 | 0.334 |
| Freeze claim layer | LOYO Brier | 0.050 vs 0.063 | 0.050 vs 0.063 |
| Freeze | 2010-01-10 Hendry / Polk vegetables S | — | 0.236 / 0.269 |
| Drought-heat | ρ / flash-drought share c / heat coefficient | 0.454 / 0.746 / 0.116 | 0.457 / 0.797 / 0.117 |
| Drought-heat | Permutation p (heat, flash drought) | 0 / 0 | 0 / 0 |
| Drought-heat | Season model exposed-row LOYO Spearman | 0.545 | 0.544 |
| Drought-heat | Peanut / cotton / grain | 0.335 / 0.297 / 0.249 | 0.322 / 0.275 / 0.249 |
| Drought-heat claim layer | LOYO Brier | 0.1365 vs 0.227 | 0.1365 vs 0.227 |

Result: accuracy is equivalent to before (all differences ≤ 0.02, within noise), and the threshold tables (pure meteorology, no crop) are unchanged. The point of the change is the definition: a crop on its planting day no longer has 0 value.

## Monthly settlement model U1/H1 (rerun, evening of 2026-10-19)

Chain: `U_zero_inflated/fit_U1_final_2004_2024.py` (monthly table + storm-day table, new φ) → `Y_tail_fix/fit_tail.py` → `N_map_module/build_saved_run.py --model H1_core_extent --run censored_rma_v6`. The import chain also needs `T_moisture_candidates/predictions.csv.gz` and `monthly_weather.csv` and `dataset.csv` of the research directory, which were copied to `T_moisture_candidates/` and `_inputs/monthly_county_grade_2026_10_01/`, and `R` in `C_censored_rma/pilot/fit_censored_damage_model.py` was changed to a relative path. Logs `logs/month_*.log`.

| Quantity (H1_core_extent, LOYO 2004–2024) | Before | After |
|---|---|---|
| Total ratio | 1.226 | 1.221 |
| 2017 / 2022 / 2024 year ratio | 0.837 / 1.322 / 1.001 | 0.830 / 1.318 / 0.995 |
| Storm-month Spearman | 0.461 | 0.463 |
| Top-decile ratio | 1.262 | 1.249 |
| Large-payment county-months within 2× / within 3× | 0.427 / 0.557 | 0.427 / 0.550 |
| Irma / Ian / Milton event ratio | 0.616 / 1.041 / 1.024 | 0.613 / 1.038 / 1.023 |
| policy_v2 all passed | Yes | Yes |

U1 itself: total ratio 1.195 → 1.191, storm-month Spearman 0.457 → 0.459. `censored_rma_v6` was rebuilt on the new predictions (250 month files, `source_predictions_sha256` in the index updated). The feature is still disabled in the interface, and whether to delete it is pending.

## Other

- The Methods sentence "f is 0 for annuals" in the paper was rewritten in the Crop-Agent repository (not committed).
