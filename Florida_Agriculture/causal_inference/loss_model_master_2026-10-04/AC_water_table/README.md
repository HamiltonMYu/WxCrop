# AC. NWM water table depth (zwattablrt) as a flooding variable (2026-10-09)

`policy.json` is frozen first. `build_water_table_daily.py` streams the NWM v3 retrospective rtout `zwattablrt` (depth from the surface to the top of the saturated layer, discrete values 0/0.1/0.4/1.0/2.0 m, 250 m, 3 hours), 249 time chunks × 39 tiles, 49 GB read anonymously from S3 without writing to disk, 2003-12-04 … 2023-01-31. It uses the same cropland mask as the S term (FSAID parcels), the same county labels and the same area weights. `daily/` holds the county-day summaries, and `test_water_table.py` → `county_month_water_table.csv` (15,410 county-months) and `water_table_test.json`.

## The variable itself: Florida cropland is saturated almost all year in NWM

| Monthly feature (fraction of cropland area) | Median | 25% | 75% |
|---|---|---|---|
| Maximum area fraction with water table ≤0.1 m | 0.70 | 0.42 | 0.90 |
| Days per month with ≥10% of area at water table ≤0.1 m | 30 | 24 | 31 |
| County mean "hours with water table ≤0.1 m" per month | 240 | 119 | 374 |

NWM puts 70% of the cropland of the median county within 10 cm of the water table, on 30 days of every month. This does not match Florida fields under managed drainage ditches. It also means the variable is "always on", like surface head, and lacks the contrast needed to separate flooded months from ordinary months.

## Design test (AB §7 definition: county × crop group and month two-way fixed effects, controlling for continuous wind, daily maximum rain and monthly total rain, 200 within-county permutations)

| Sample | Feature | Coefficient [CI] | Permutation p |
|---|---|---|---|
| All 21,973 | Six water table features | −0.001 … +0.001 | 0.29–0.98, none exceeds permutation |
| Non-storm months | Six water table features | −0.002 … −0.001 | Three are "significant" but the **sign is negative** |
| Storm months 514 | Area fraction saturated to the surface | +0.048 [−0.000, 0.097] | 0.03 |
| Storm months | Area fraction ≤0.1 m | +0.044 | 0.055 |
| Storm months | The other four | — | 0.09–0.93 |

With surface head h in the same model, h stays at +0.016 (p significant) and the water table features at +0.001. The water table brings no information beyond h.

## Direct check: the 15 non-storm county-months with the largest loss

By each county's own climate, only 3/15 have a ≤0.1 m area fraction above the county 90th percentile, and 3/15 have hours above the 90th percentile. These 15 county-months concentrate in Hendry (051) and Palm Beach (099), the EAA artificial water control area. Among them 2021-04, 2022-04 and 2012-02 are dry-season months. The NWM water table features there are near zero while payments are still large. This shows that the "excess water" claims there are unrelated to the NWM hydrologic state.

## Result (by the pass rule)
Not passed. The full sample and the non-storm months do not exceed permutation, and only 3 of the 15 county-months are anomalous. The marginal positive effect in storm months (p=0.03) is a shadow of rain and wind, like h. **Neither of the two NWM retrospective variables related to in-field water (surface head, water table depth) expresses flooding in Florida farmland.** The reason is that the model has no artificial drainage: it computes cropland as saturated all year. Together with the NWM soil moisture of the T item, the NWM hydrology route can be closed for Florida.

## Next steps (not executed)
1. USGS NWIS shallow well daily water levels: first verify whether the real water level rises in those 15 county-months. If the measured water level does not move either, "flooding" is not the mechanism of these claims, and the work should turn to variables for disease and harvest delay (consecutive rainy days, low sunshine).
2. ERA5-Land surface soil water saturation hours: independent of NWM, covers the full period and can be done in half a day. It is also a land surface model without drainage, so the expected result is similar to NWM.
3. Sentinel-1 inundation maps (from 2015): ground truth for only 7 storms, used for validation and not as a feature.
