# AG. Soil drainage class × rain/proxy/wind, inter-storm interval (2026-10-09)

`policy.json` is frozen first. `run_tests.py` → `results.json`. Peak wind always uses the piecewise-linear relu(18/25/33) (the lesson from AF).

## Data
- **SSURGO** (Soil Data Access online query, `ssurgo_fl_mapunits.csv`, 3,962 map units, 74 survey areas): survey areas are matched to counties by name and not by geometry. County features are the acre-weighted share of map units that are "poorly or very poorly drained" share_poor (median 0.58) and the annual minimum water-table depth wtdep_cm (median 28 cm). 49 of the 50 counties in the insurance panel were matched. Only Broward is missing (its survey area is named by split into eastern/reservation parts). The other unmatched survey areas are national parks, preserves and counties not in the insurance panel. This is whole-county natural drainage. It is not farmland and not artificial drainage.
- **Inter-storm interval** (`county_month_prior_storm.csv`): days between storms with county p90 ≥18 m/s. Of 1,317 wind-affected county-months, 209 had a prior storm within 30 days (mainly the years 2004, 2005, 2016, 2024) and 372 within 60 days.

## Results

| Interaction | Sample | Coefficient [CI] | Permutation p | Verdict |
|---|---|---|---|---|
| Poor-drainage share × rain | All / non-storm months | −0.003 / −0.003 | 0.27 / 0.09 | None |
| Poor-drainage share × water-table proxy | All / non-storm months | **−0.008 / −0.009** | 0.00 / 0.00 | Exceeds permutation but the **sign is negative** |
| Poor-drainage share × wind T | All | −0.003 | 0.98 | None |
| Shallow water table (−depth) × rain | All / non-storm months | −0.007 / −0.004 | 0.00 / 0.015 | Exceeds permutation but the **sign is negative** |
| Shallow water table × water-table proxy | All / non-storm months | **−0.012 / −0.011** | 0.00 / 0.00 | Exceeds permutation but the **sign is negative** |
| Shallow water table × wind T | All | −0.045 | 0.24 | None |
| Wind T × prior storm within 30 days | 154 wind-affected county-months | +0.064 [−0.020, 0.147] | 0.63 | None |
| Wind T × prior storm within 60 days | 292 | +0.021 | 0.87 | None |
| Wind T × number of storms already in the season | 390 | −0.008 | 0.93 | None |

## Reading
1. **Inter-storm interval: no effect.** In the four-storm sequence of 2004, the later storms did not cause a larger or smaller loss rate than isolated storms, at least on the county × crop group × month scale. A possible reason is that the denominator of the loss rate (liability) is fixed within the year, and the previous storm already dropped the fruit that could drop, so the two directions cancel.
2. **Drainage class: there is an effect but the direction is reversed, and reversed for good reason.** In counties with worse natural drainage and shallower water tables, the effect of rain and the water-table proxy on the loss rate is **smaller**, and it stably exceeds permutation. This is the clue seen in AD/AE: the places in Florida with the worst natural drainage (EAA organic soils, southern flatwoods) are exactly where artificial drainage is strongest and the crop systems are most tolerant of wet conditions (sugarcane, bedded vegetables). SSURGO records the natural state, and artificial drainage reverses it. So this variable can be used, but it has to be interpreted as a "reverse proxy for artificial drainage intensity" and not by the literal physics of "poor drainage → wetter". By the sign requirement in the policy the verdict is **fail**. As an explanatory variable it explains why the measured water-table interaction in storm months cannot be derived from rain.
3. Neither candidate brought a new interaction term to S. At this point, only two of this round's candidates (duration, interval, drainage, NWM water table, proxy) stand: **wind × rain** (AB §6) and **wind × measured water table** (AD §3, only counties with wells).

## Addendum: testing the assumption "poor natural drainage = strong artificial drainage" (2026-10-09)

The user pointed out that this association is unproven. Two tests:

**1. Measured wells: in counties with poor natural drainage, is the water-table response to rain large or small?** (12 counties with both wells and soil data)

| Metric | Spearman with poor-drainage share | Spearman with annual minimum water-table depth |
|---|---|---|
| Gain from rain anomaly → water-table anomaly | **+0.38** | **−0.59** |
| Calibrated τ (drainage time) | −0.29 | +0.28 |

In counties with poor natural drainage and a shallow water table, the measured water-table response to rain is **larger**, not smaller. The assumed mechanism (artificial drainage drains the water away) **does not hold**: the water does rise, but the rise did not produce more payments.

**2. Is the interaction still negative within a single crop group?** (non-storm months, poor-drainage share × water-table proxy)

| Crop group | Counties | Interaction |
|---|---|---|
| Citrus | 23 | −0.004 [−0.008, 0.000] |
| Vegetables | 25 | +0.001 [−0.005, 0.007] |
| Grains and oilseeds | 22 | **−0.008 [−0.010, −0.005]** |
| Cotton | 19 | **−0.014 [−0.023, −0.005]** |
| Peanuts | 20 | **−0.013 [−0.022, −0.005]** |

The negative sign comes from field-crop counties in the north and the Panhandle, and not from the sugarcane and vegetables of the EAA. It is absent in citrus and vegetables. So the explanation of a "wet-tolerant crop system" does not hold either.

**Result**: the negative sign is real, but both mechanisms I proposed were rejected. Two candidate explanations remain, and neither has been tested:
- **Ecological fallacy**: the county-level "poor-drainage share" describes the whole county, while farmland lies exactly on the best-drained parcels within the county. In counties with a high poor-drainage share, the drainage advantage of farmland relative to the county mean is in fact larger. Testing this requires intersecting SSURGO map units with FSAID parcels and computing the "drainage class on farmland" instead of the whole-county one.
- **Insurance and adjustment behavior**: in counties with poor drainage, claims on field crops may be mostly for drought and price reasons, and excess-moisture losses there are assigned to other cause codes. The RMA cause-code distribution could be stratified by county drainage class to check this.

Until these two are done, this variable **does not enter any model or explanation**, and the paper reports only "sign negative, mechanism unknown".
