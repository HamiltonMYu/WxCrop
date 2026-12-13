# AE. Rainfall-driven water table proxy calibrated with wells (2026-10-09)

`policy.json` is frozen first. `run_bucket.py` → `county_month_bucket_proxy.csv` (67 counties × 2004–2024 months) and `bucket_results.json`. `run_antecedent.py` (added after the fact, marked as such) → `antecedent_results.json`.

Model: linear reservoir S_t = (1 − 1/τ)·S_{t−1} + P_t, with county-day AORC rainfall as input (same source as r). The monthly feature is the z-score of the within-month maximum S relative to the county × calendar month. τ is chosen in the 13 counties with wells by Spearman correlation with the measured water level anomaly (AD). Counties without wells use the median of 45 days.

## 1. Calibration: most of the well water level can be derived from rain

| County | τ days | Proxy vs measured Spearman | Daily maximum rain only vs measured |
|---|---|---|---|
| Hendry 051 | 45 | 0.85 | 0.43 |
| Palm Beach 099 | 30 | 0.82 | 0.45 |
| Collier 021 | 60 | 0.80 | 0.37 |
| St. Lucie 111 | 60 | 0.89 | 0.49 |
| Lee 071 | 60 | 0.85 | 0.37 |
| Miami-Dade 086 | 45 | 0.77 | 0.54 |
| The other 7 counties | 20–90 | 0.63–0.84 | 0.27–0.59 |

The rainfall proxy with 20–90 days of memory has a median correlation of 0.80 with measured water level, twice that of rainfall without memory. Within the panel the Spearman between proxy and measurement is 0.80.

## 2. Design test

| Test | Measured water level | Proxy |
|---|---|---|
| (a) 13 well counties, main effect (controlling for wind and rain) | +0.0078, permutation p=0.00 | **+0.0070, p=0.00** ✔ |
| (a) 13 well counties, wind × water level interaction (controlling for wind, rain and their interaction) | +0.068, p=0.015 | **−0.036, p=0.23** ✘ |
| (b) Statewide 67 counties, main effect | — | +0.0128 [0.007, 0.018], p=0.00 |
| (b) Statewide, main effect in non-storm months | — | +0.0107, p=0.00, and NWM h is −0.001 in the same model |
| (b) Statewide, main effect in storm months | — | −0.024, p=0.06 |
| (b) Statewide, wind × proxy | — | −0.036, p=0.025 (negative) |
| Post hoc: wind × previous month water level (measured / proxy) | +0.020, p=0.49 | −0.011, p=0.69 |

## Result
1. **The proxy reproduces the main effect.** In the well counties the main effect of the proxy is almost the same as that of the measurement. Statewide in non-storm months the proxy gives +1.1 percentage points per standard deviation, exceeds permutation and pushes NWM h to zero. It is the only flooding axis candidate so far that is statewide, covers the full period, is consistent every day and carries antecedent moisture memory. It is suitable to replace NWM h as the h of the map.
2. **The proxy does not reproduce the wind × water level interaction**, and neither does the previous month state. This shows that the information carried by the measured water level within a storm month is the **actual same-month response to the heavy rain**. It is set by drainage capacity, drainage operations and coastal storm surge, and is not a function of rain. This is exactly the failure branch preset in the policy: this part of the well information cannot be derived from rain.
3. The answer to the question of "stitching the well network" therefore has two halves. As a **flooding axis** it is not stitched, and the proxy is used, which is consistent and fully covering. The wells serve as an **observation correction layer**, only in counties with wells and only in storm months, using the measured anomaly to correct the wind effect. After 2015 the Sentinel-1 inundation extent can be used to check whether this correction corresponds to real inundation.
4. The main effect of the proxy is negative in storm months (the residual after collinearity with wind and rain). This shows that in storm months it no longer provides information beyond rain, and the flooding axis in storm months should be dominated by wind × rain, which agrees with AB §6.
