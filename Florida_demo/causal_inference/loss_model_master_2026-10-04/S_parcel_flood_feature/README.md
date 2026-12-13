# S. Parcel-level NWM inundation feature: treat ponding like wind (2026-10-05)

`policy.json` is frozen first. NWM retrospective v3 surface ponding (250 m, 3 hours) 2003-12 … 2023-01, 249 time chunks, 39 tiles, 4.1 GB streamed without writing to disk. FSAID parcels are rasterized to the same grid to give the cropland mask (490,000 cells, 30,300 km², 20% of the land). For each county and day: the area fraction of cropland with daily peak ponding ≥25/50/100/200 mm, the area fraction wet in all 8 samples of the day, and p50/p90 depth. For the month: the maximum and the number of days above threshold. `county_month_parcel_flood.csv` 15,343 county-months.

## Distribution of the feature itself
Monthly maximum of the cropland area fraction with ≥50 mm: median 0, 90th percentile 0.8%, 99th percentile 6%. Monthly maximum of cropland p90 depth: median 2 mm, 99th percentile 50 mm. The surface ponding on farmland simulated by NWM is extremely sparse.

## Model comparison (2004–2022 leave-one-year-out. The first round gave NaN because the sparse features degraded the scale, and it was rerun with a fixed physical scale + Adam fallback)
| Variant | Pooled ratio | wRMSE | Non-storm months predicted / observed | Non-storm months wRMSE / all-zero |
|---|---|---|---|---|
| v5 (county-mean ponding) | 1.25 | 0.0289 | 352 / 245 | 0.0157 / 0.0155 |
| Parcel inundation fraction + days above threshold | 1.26 | 0.0299 | 352 / 245 | 0.0157 / 0.0155 |
| Parcel p90 depth + ≥100 mm fraction | 1.23 | 0.0288 | 352 / 245 | 0.0157 / 0.0155 |
| All five new features | 1.23 | 0.0289 | 352 / 245 | 0.0157 / 0.0155 |
| No ponding at all | 1.26 | 0.0299 | 353 / 245 | 0.0157 / 0.0155 |

In the full-sample fit the θ of all five new features is 0 (days above threshold 0.05 is negligible). **No variant beats all-zero in non-storm months.**

## Result: not a problem of the aggregation but of the variable
For the 15 non-storm county-months with the largest loss (Manatee 2012-04 $5.0M, Collier 2011-09 $5.1M, Jackson 2015-10 $4.4M and others), the NWM cropland inundation fraction is 0 in all and the county-mean depth is under 2 mm. These are excess water claims: continuous rain, soil saturation, disease and harvest delay, occurring on farmland with drainage ditches, and they do not show as ponding in a 250 m surface head field. The surface ponding of NWM rtout measures something else.

## Outputs
`policy.json`, `build_parcel_flood_daily.py`, `masks.npz`, `daily/` (249 chunks), `county_month_parcel_flood.csv`, `test_flood_feature.py`, `predictions.csv.gz`, `summary.json`, `summary_nan_run.json`, `build.log`, `test.log`.
