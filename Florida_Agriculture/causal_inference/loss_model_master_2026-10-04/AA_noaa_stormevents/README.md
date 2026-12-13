# AA. NOAA StormEvents download and inventory (2026-10-08)

Purpose: find validation data for the daily composite index S on the map that is independent of RMA. Source: the NCEI Storm Events Database. `raw/` holds the nationwide details files for 1996–2026 (31 gz files, 294 MB, taken directly from ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/). `florida_stormevents_1996_2026.csv.gz` holds 34,946 Florida records with 51 columns. `nws_zone_county_FL_bp05mr24.psv` is the lookup table from NWS forecast zones to counties (126 rows, the FL part of weather.gov bp05mr24.dbx).

## Fields
Start and end date-time (to the minute), CZ_TYPE (C county 27,111 records, Z forecast zone 7,834 records), CZ_FIPS/CZ_NAME, EVENT_TYPE, DAMAGE_PROPERTY, DAMAGE_CROPS (text, with K/M/B suffix), MAGNITUDE, narrative text.

## Crop-loss coverage
- 362 records have a crop-loss amount, totaling $7.03 billion (1996–2026). By type: hurricane 52 records $3.89 billion, frost 107 records $950 million, flood 21 records $580 million, tropical storm 17 records $480 million.
- There are 1,769 tropical-cyclone records, and only 69 of them have a crop amount. Amounts are mostly recorded by forecast zone (Z) (244/362), and 118 records are by county (C).
- Compared with RMA hurricane payments by month:

| Month | StormEvents crop loss $M (records) | RMA hurricane payments $M |
|---|---|---|
| 2004-08 Charley | 285 (3) | 46.7 |
| 2004-09 Frances/Jeanne | 247 (11) | 42.2 |
| 2005-10 Wilma | 66.5 (4) | 67.3 |
| 2017-09 Irma | 635 (13) | 100.3 |
| 2018-10 Michael | 1,500 (10) | 24.3 |
| 2022-09 Ian | **0 (0 / 66 records)** | 177.0 |
| 2023-08 Idalia | 337.5 (5) | Not in RMA >5M |
| 2024-09 Helene | 300 (4) | 11.0 |
| 2024-10 Milton | **0 (0 / 82 records)** | 113.2 |

Reading: the crop amounts in StormEvents are total estimates filled in by NWS offices by zone after the event (for example, Michael's $150 million is spread evenly over 10 forecast zones). They are on a different order of magnitude from RMA, and Ian and Milton, the two largest recent storms, have no crop amount at all. It cannot serve as a loss amount, and its county coverage is incomplete, so **it is not reliable as a judge of "loss per county per event"**.

## Where it is useful
1. Event start and end times are to the minute, by county or forecast zone, and cover all storms and non-cyclone events (thunderstorm wind, flood, frost). This is the source of **daily event existence**: it can verify whether county-days with high S correspond to a recorded event, without verifying amounts.
2. There are 192 non-cyclone crop-loss records after 2004, mostly frost (78) and thunderstorm wind (47), with almost none for excess moisture, so it does not help with excess-moisture claims in non-storm months.
3. Frost is the second largest crop-loss type in StormEvents, while the four components of S contain no temperature. This is a structural gap of S as a "composite hazard tier".

## Result
StormEvents is suited to validating "event detection" by S (county-day S against event presence, event type, and number of forecast zones). It is not suited to validating amounts or ranking. Ranking validation still needs EAGLE-I (daily power outages) and the monthly RMA d.

## Fit and validation (2026-10-08, `fit_s_vs_stormevents.py` → `s_vs_stormevents_summary.json`, `county_event_damage_vs_S.csv`)

Input: `research/ipwt_daily/four_factor_index_2026_10_02/daily_factors.npz` (raw values of w, r, h, d for 67 counties × 2004-01-01…2024-12-31). S is computed after normalizing by the frozen Q95 in candidate.json. Labels: StormEvents events are expanded to county-days by start and end date (forecast zones are mapped to counties through bp05mr24) and split into TC, non-cyclone wind WIND, FLOOD, the combined WEATHER, and FREEZE as a negative control. 513,567 county-days.

### 1. Event detection (AUC. In parentheses, the share of county-days with an event among the top 1% of S county-days)

| Category | Positive county-days | S | w only | r only | h only | d only |
|---|---|---|---|---|---|---|
| TC | 1,760 | 0.913 (0.12) | **0.946** (0.18) | 0.900 | 0.838 | 0.729 |
| WIND | 5,266 | 0.803 (0.07) | 0.621 | **0.872** (0.08) | 0.745 | 0.587 |
| FLOOD | 3,495 | **0.894** (0.19) | 0.613 | 0.864 | 0.878 | 0.775 |
| WEATHER | 9,913 | 0.849 (0.32) | 0.668 | **0.873** (0.34) | 0.800 | 0.668 |
| FREEZE (control) | 434 | 0.282 | 0.482 | 0.201 | 0.332 | 0.334 |

S detects wind, rain and water events and does not detect freeze at all (below 0.5, because freeze days are dry and calm). This agrees with the expectation that "S contains no temperature". But S is not optimal: cyclones are detected better by w alone, and wind and the combined category are better by r alone.

### 2. Fitting the four-factor weights with StormEvents (logistic, log1p scale, leave-one-year-out 2004–2024)

| Target | Held-out-year AUC (fitted) | Equal-weight S | Coefficients w / r / h / d |
|---|---|---|---|
| WEATHER | 0.875 | 0.849 | 2.88 / 2.38 / 0.46 / 0.36 |
| TC | 0.958 | 0.913 | 10.0 / 1.26 / 0.21 / 0.50 |

Under the fitted weights, h and d are only 1/6 to 1/8 of w and r, so the equal-weight formula overestimates ponding and wet duration. This agrees with the ablation result of item R on the RMA labels (removing h and d loses almost no accuracy).

### 3. Ranking of county-level loss amounts (max S within the event window)

| Amount | County events | Pooled Spearman S / w | Median within-event Spearman S / w (events with ≥5 counties) |
|---|---|---|---|
| Crop loss | 106 (47 events) | 0.65 / 0.68 | 0.16 / 0.20 (only 5 events) |
| Property loss | 4,484 (1,798 events) | 0.38 / 0.37 | 0.00 / 0.00 (194 events) |

The pooled correlation reflects only the cross-event scale of "big storms cause more loss than thunderstorms". S can hardly reproduce the ranking of amounts across counties within the same event (Irma crop 0.16, Michael 0.39, Milton 0.70. Property median 0). The county-level amounts in StormEvents are rough estimates filled in by offices by zone and have no resolution between counties themselves, so this result mainly speaks about the labels and not about S.

### Result
- StormEvents can serve as **event-detection** validation of S: AUC 0.80–0.91 for wind, rain and water categories, and the freeze negative control passes.
- It **cannot** serve as validation of S for amounts or ranking between counties. Ranking still needs the monthly RMA d (the storm-month result with Spearman 0.46 already exists) and EAGLE-I.
- Both independent labels (RMA ablation, StormEvents fit) point to the same change: the weights of h and d should be far smaller than those of w and r. If S keeps a product form, it should be split by hazard (S_storm mainly by w, the flooding axis mainly by r) and not use four equal-weight terms.
