# AI. Quantile mapping between HRRR and ERA5, and HRRR as the wind source for S (2026-10-09)

`sample_hrrr_county_gust.py`: uses the repository's HrrrWindProvider (fetches only GUST by .idx byte range) to take the daily maximum gust from the HRRR 3 km hourly analysis fields, and obtains the county mean for 67 counties through the county projection of Weather_Counties. Sample: one day every 3 days in June–November of each year 2016–2024, plus the complete windows of Matthew, Irma, Michael, Ian, Idalia, Debby, Helene and Milton, 578 days in total. 576 days succeeded (the HRRR archive is missing 2 days) and 559 days have ≥20 hourly fields. `daily/*.json` holds the county-mean gust and coverage.

## 1. HRRR → ERA5 quantile mapping (`hrrr_to_era5_quantile_map.json`)

| | Value |
|---|---|
| County-day Spearman (pooled / within-county median) | 0.742 / 0.748 |
| HRRR ÷ ERA5 at q50 / q90 / q95 / q99 | 0.913 / 0.956 / 0.952 / 0.955 |
| Per-county q95 ratio | Median 0.958, range 0.87–1.04 |

The HRRR county-mean daily maximum gust is 4–9% lower than ERA5 overall. The difference varies slightly with quantile and little between counties. The mapping table gives the 1–99 quantile correspondence by county (and a pooled version). Replacing an HRRR value with the ERA5 value at the same quantile lets the display layer keep the 30-year ERA5 Q95 baseline. Note that this is a mapping of county means and does not apply to grid-cell values.

## 2. HRRR as the wind source of S_storm (same sampled days, parameters fixed at v2)

| Wind source | UF/IFAS cross-event agreement rate | Helene / Idalia | NASS post-2017 citrus Spearman (73 county-seasons) |
|---|---|---|---|
| HURDAT rule (current) | **0.701** | **0.62** / 0.53 | **0.760** |
| ERA5 gust only | 0.640 | 0.26 / 0.53 | 0.735 |
| HRRR gust only | 0.664 | 0.34 / **0.61** | 0.728 |
| HRRR only ÷ 1.3 | 0.661 | 0.34 / 0.60 | 0.726 |
| HURDAT on storm days, HRRR ÷ 1.3 otherwise | 0.701 | 0.62 / 0.53 | 0.758 |

HRRR is better than ERA5 (agreement rate 0.664 vs 0.640, Helene 0.34 vs 0.26) but still clearly below the HURDAT parametric wind field. HRRR is best only for Idalia. As a fallback source for non-storm days, HRRR and ERA5 give the same result, because HURDAT decides within the storm window.

Limitation: here HRRR uses the county mean and HURDAT uses the county p90. The county p90 of HRRR may be closer to HURDAT, but the projection of Weather_Counties gives only the mean, and it was not computed separately.

## Result
1. The quantile mapping is done. The difference between HRRR and ERA5 is a mild systematic underestimate and can be used directly for linking the display-layer baseline.
2. The wind-source rule for S is unchanged: storm days use the parametric wind field (historical HURDAT, real-time hurricane center track), and other days can use either HRRR or ERA5. Real-time runs take HRRR and historical recomputation takes ERA5, and after the mapping the two have the same basis.
3. HRRR cannot replace the parametric wind field for ranking hurricane counties, at least not on the county-mean basis.

## 3. HRRR county p90 / p95 / max as wind source (`sample_hrrr_county_quantiles.py`, `source_check_quantiles.py` → `source_check_quantiles.json`, 2026-10-09)

Same 559 days. The HRRR 3 km daily maximum gust is projected by nearest neighbor onto the 1 km county grid, and county quantiles are taken and ÷1.3 to convert to sustained wind. On storm grid cells (HURDAT ≥18) the median HURDAT p90 is 24.8 m/s, and the median HRRR p90/1.3 is 14.9 and p95/1.3 is 15.2. The county-to-county Spearman between the two is 0.32.

| Wind source | UF/IFAS cross-event agreement rate | Helene | NASS post-2017 citrus |
|---|---|---|---|
| HURDAT rule | **0.701** | **0.62** | **0.759** |
| HRRR county mean /1.3 | 0.661 | 0.34 | 0.727 |
| HRRR p90 /1.3 | 0.668 | 0.36 | 0.675 |
| HRRR p95 /1.3 | 0.670 | 0.37 | 0.649 |
| HRRR max /1.3 | 0.671 | 0.38 | 0.608 |
| HURDAT on storm days, HRRR p90 otherwise | 0.701 | 0.62 | 0.744 |

Taking a higher quantile raises UF/IFAS only slightly by 0.01, NASS actually falls (the higher the quantile, the worse), and Helene is still only 0.36. The problem is not how the county is summarized. The HRRR analysis field itself underestimates hurricane wind speed by about four tenths, and its ranking between counties is inconsistent with the parametric wind field. **The conclusion is unchanged**: the wind source for hurricane days is the parametric wind field, and HRRR serves only for non-storm days and as the real-time fallback.

## 4. Can the HRRR wind source give a usable percentage after refitting (`hrrr_refit_S.py` → `hrrr_refit_S.json`, `AH_new_S/hrrr_params_v21.json`, 2026-10-10)

Sections §2–3 applied the HURDAT-basis parameters directly to HRRR wind. The HRRR core wind speed is only six tenths of the HURDAT value, so S is bound to be low. Here the parameters of S are instead **refitted** with HRRR county p90/1.3 on the 2016–2024 panel (5,319 county × group × month rows, 1,130 storm rows) (ρ=2 fixed). θ is about 1.5 times the HURDAT version, a 0.49, γ 0.76, w0 3.9. That is, a larger sensitivity compensates for the low wind.

| | HRRR refit | HURDAT refit on the same rows / v2.1 |
|---|---|---|
| RMA leave-one-year-out storm-month Spearman | 0.396 | 0.401 |
| Total ratio / exposure tiers | 0.92 / 0.85, 1.15, 0.80, 0.90 | 1.04 / 0.96, 1.22, 0.91, 1.08 |
| UF/IFAS cross-event agreement rate | 0.684 | 0.703 |
| Helene / Idalia | 0.44 / **0.64** | **0.65** / 0.55 |
| NASS post-2017 citrus | 0.673 | 0.753 |
| S/κ magnitude ratio to d_prod | 0.78 | 0.68 (this subsample) |

Result: after refitting, the percentages of the HRRR version are **usable but slightly worse**. Within RMA they are almost level, the external ranking is lower by 0.02–0.08, large fast-moving storms such as Helene remain a weak point, and Idalia is actually better. It suits the role of a **degraded real-time path when no hurricane center track is available**. It must use its own parameters (`hrrr_params_v21.json`), and the HURDAT parameters must not be applied to HRRR wind. The reply should state that the wind source is a model analysis field and that the ranking accuracy is lower.
