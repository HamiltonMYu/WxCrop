# AK. Citrus tree age × wind (2026-10-09)

`policy.json` is frozen first. `run.py` → `county_citrus_age_by_year.csv` and `results.json`.

Tree age source: the parcel planting year estimates in `Florida_Agriculture/crop_age.json` (start of Landsat greenness, heuristic, medium confidence), linked to the FSAID-13 citrus parcels (A). **Only 517 / 4,115 citrus parcels have a tree age estimate (12.6%)**, in 19 counties. At county level the mean tree age, the share of ≤8 years and the share of ≥30 years are computed with area weights and projected by year.

| Test | Result | Permutation / p |
|---|---|---|
| TAP excess over baseline (log) ~ exposure × mean tree age | +0.004 | p=0.30 |
| TAP ~ exposure × share of old trees | **−0.149** | p=0.048 (clustered by year) |
| TAP ~ exposure × share of young trees | ≈0 | — |
| RMA citrus county-month DiD: wind × mean tree age | +0.058 | permutation p=0.42 |
| Wind × share of old trees | −0.020 | p=1.0 |
| Wind × share of young trees | −0.057 | p=0.045 (marginal) |

Reading: tree age has no reliable modifying effect on wind damage. In counties with a high share of old trees TAP receives **less** TAP per unit of wind, which is the opposite of "old trees are more vulnerable". It more likely reflects an institutional feature, that old HLB groves are not replanted while TAP compensates replanting. In RMA the counties with a high share of young trees have a slightly lower loss rate, which is consistent with young trees bearing less fruit, but it is only marginally significant. The tree age data cover only 13% of parcels, so no conclusion holds. **Not adopted**, recorded as a data limitation. Retesting needs the tree counts by age from FCS (the Commercial Citrus Inventory has a county-level table by age, not parsed).
