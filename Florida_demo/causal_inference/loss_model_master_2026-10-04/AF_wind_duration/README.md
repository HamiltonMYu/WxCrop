# AF. Strong wind duration (2026-10-09)

`policy.json` is frozen first. `build_wind_duration.py`: same HURDAT2 hourly parameterized wind field as the v2 wind exposure, same 1 km county grid. For each grid point and each storm it counts the hours with ≥18 / ≥25 / ≥33 m/s, takes the county p90 and the cropland-weighted mean, and sums over storms for the county-month. `storm_county_wind_duration.csv` (6,566 rows), `county_month_wind_duration.csv` (4,690 county-months). The Spearman between duration at ≥18 m/s and peak wind p90 in wind-affected counties is 0.69, and the longest county p90 duration is 74 h (Irma).

## Design test (AB §7 definition, Florida county × crop group and month, 200 permutations)

| How peak wind is controlled | Sample | Duration ≥18 h | Duration ≥25 h |
|---|---|---|---|
| Single log-linear term | All | +0.015, p=0.00 | +0.030, p=0.00 |
| Single log-linear term | Storm months T=1 | −0.033, p=0.06 | +0.015, p=0.08 |
| Single log-linear term | County-months with wind ≥18 m/s | +0.002, p=0.73 | −0.007 |
| Wind exposure tier dummies | All | +0.012, p=0.00, absorbs the 33–42 tier | +0.020 |
| **Piecewise linear relu(18/25/33), the shape of U1** | All | **+0.002 [−0.005, 0.009]** | **−0.014 [−0.021, −0.007]** |
| T × duration ≥18 h | All | −0.016, p=0.34 | — |

Reading: duration looks significant under "full sample + single linear wind term" because the linear term cannot capture the threshold shape of wind, and duration substitutes for it in separating storm months from non-storm months. With tier dummies it then speaks for the peak wind inside each tier. Once peak wind is controlled with the piecewise linear shape of U1, the coefficient of duration goes to zero or turns negative. Wind-affected county-months alone also give zero. **Not passed**, and by the policy it does not enter the model test.

## Result
In the parameterized wind field, duration and peak wind are determined by the same set of storm parameters (maximum wind speed, radius, translation speed), so their information overlaps heavily (0.69), and peak wind has already absorbed the part that can be explained. The underestimate in the 20–25 m/s periphery is not caused by an omitted duration. Separating duration requires independent observed wind (hourly wind from ASOS/buoy stations), and not another summary of the same parameterized model.
