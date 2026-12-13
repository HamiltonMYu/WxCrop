# AT. Can the official NHC forecast make H/S more accurate (v1 2026-10-11, v2 and v3 2026-11-18)

## v3 (2026-11-18): lead time counted to the target day (adopted for the paper table)

The "L h before" of v2 is timed relative to the storm: it takes the last advisory issued at least L h before the first appearance of ≥18 m/s in Florida and uses that one advisory for every day after it. The freeze and dry-heat tests and the product are timed relative to the day on the map. The two differ when the strongest day of the storm is later than the first arrival of wind. For Ian, the v2 "24 h" advisory (2022-09-26 12Z) was issued 55 h before landfall. v3 retests with the definition of the other two hazards. The design `policy_v3_dayahead.json` was written before the computation, and the evaluation function is the original one of `eval_daily_v2.py`. Rain, reference, parameters, storm windows and metrics are all unchanged. On 2026-11-18 the user decided that the paper table uses v3.

**Definition.** The wind for UTC day D at lead L days = the maximum over the hours within day D of the wind field of the last official forecast whose start time is no later than 12 UTC of day D−L (issued at about 15 UTC), county p90. On days when the wind in Florida is below 10 m/s it falls back to ERA5÷1.3. Storm sample = storms that already have an advisory before the cutoff time of their first ≥18 m/s day. The secondary definition early = cutoff time 12 h earlier (00 UTC of day D−L).

Pipeline: `build_dayahead.py` (74 s) → `eval_dayahead.py` (→ `eval_dayahead.json`). Forecast rain `build_nbm_rain_dayahead.py` → `eval_dayahead_rain.py` (→ `eval_dayahead_rain.json`). NBM gust `build_nbm_daily_dayahead.py` (the result is merged into `nbm_2021_2024` of `eval_dayahead.json`). The three intermediate csv files are not committed.

| Lead | Storms | County ranking | H≥1 count ratio | severe storms hit/events, false alarms | Total loss ratio [95%] | Loss ratio of ERA5 only on the same storms | early definition: storms, loss ratio |
|---|---|---|---|---|---|---|---|
| 1 day | 69 | 0.95 | 1.04 (1009/974) | 15/18, 2 | 0.90 [0.80, 1.01] | 0.45 | 61, 0.91 |
| 2 days | 55 | 0.89 | 1.02 (891/870) | 16/17, 2 | 0.91 [0.76, 1.07] | 0.44 | 48, 0.88 |
| 3 days | 40 | 0.88 | 0.94 (591/631) | 10/14, 1 | 0.81 [0.58, 1.07] | 0.47 | 38, 0.76 |
| 4 days | 32 | 0.82 | 0.96 | 7/9, 2 | 0.73 [0.54, 1.05] | 0.48 | 27, 0.47 |

Against v2 (0.89 / 0.82 / 0.55): 1 day is almost unchanged and 2 and 3 days rise, because the later days of a storm now use newer advisories. The 3-day numbers are the least stable (wide interval, 0.76 under the early definition, and 0.47 under the early definition at 4 days).

**Storms of 2021–2024 (NBM archive available), 12 / 8 / 5 storms at 1 / 2 / 3 days.** Forecast wind + observed rain 0.75 / 0.67 / 0.75. Forecast wind + forecast rain 0.84 [0.72, 1.08] / 0.72 / 0.76. Best-track wind + forecast rain 1.07 / 1.04 / 1.02. County wind MAE (any ≥15 m/s) is 3.7 / 4.8 / 5.9 m/s for the official forecast and 10.7 / 12.2 / 13.2 m/s for NBM gust÷1.3. The NBM loss ratio is 0.23 / 0.18 / 0.14.

**Ian.** Loss ratio with forecast wind + observed rain: v2 "24 h" 0.35. v3 at lead 1 / 2 / 3 days 0.62 / 0.46 / 0.29 (with forecast rain 0.66 / 0.50 / 0.33). ERA5 only 0.29. At lead 1 day the H ranking over 67 counties is 0.97, counties with H≥1 are 41 versus 40, and counties with H≥4 are 15 versus 19. The official forecast one day before landfall (09-27 12Z) gave 110–115 kt with the landfall point about 50 km too far north, and the observed wind was 130 kt. Ian accounts for 34% of the reference loss of the 12 storms of 2021–2024. The user decided that the paper does not discuss Ian separately.


## Supplementary test of forecast rain (2026-11-18): NBM precipitation replacing observed rain

In v2 the rain is observed in every source, so only the wind forecast was tested. Operationally the rain of forecast days is NBM, so the test is added on the storms of 2021–2024 for which the NBM archive exists (13 / 12 / 7 / 6 storms at 0 / 24 / 48 / 72 h). Design `policy_rain.json`, tables `tables_rain.md`, numbers `eval_rain_forecast.json`, scripts `build_nbm_rain.py` → `eval_rain_forecast.py`.

- Rain replaced only (best-track wind + forecast rain): county ranking 0.97–0.99, H≥1 count ratio 0.93–1.06, all severe storms hit with no false alarms, total loss ratio 0.99–1.05.
- Full forecast (NHC forecast wind + forecast rain) against wind replaced only: loss ratio at 24 h 0.657 versus 0.617, at 48 h 0.618 versus 0.594. The H≥1 count ratio rises by 0.06–0.13, county-level false alarms increase, and the county ranking falls by 0.01–0.08.
- The loss ratio of these storms is lower than the 0.89 / 0.82 of the 98 storms, mainly because of Ian: it accounts for 34% of the 24 h reference loss, and the forecast one day earlier gives only 0.35 of its loss (0.21 at 48 h). Without Ian the loss ratio with wind replaced only is 0.76 (24 h) and 0.96 (48 h).
- NBM rain itself: the county-day mean ratio is 1.04–1.25, and county-days with observed ≥50 mm are underpredicted (96–98 versus 49–77 mm). Rain enters H only through exp(0.221·r̃), so the effect on the total is small.

## v2 (2026-11-18): recomputed with the new test design, without rereading any forecast

`policy_v2.json` was frozen before any v2 number was computed (after the v1 reproduction). v2 changes only the way of evaluation, and the wind tables are still `daily_wind.csv` and `daily_wind_nbm.csv` of 2026-10-11 (copied into this directory from the old working copy, not committed to the repository).

**Why recompute.** The county wind table of v1 compared only storm × counties with "best track ≥15 m/s" (selection by outcome, so cases where the forecast puts the wind in the wrong county do not count), had no hits, misses or false alarms by tier, had no total loss, and judged the forecast only against external labels. v2 uses the same design as freeze (AZ) and dry heat (BA): the reference is the **index and loss driven by the best track**, the sample is **all 67 counties of every storm**, with a **baseline that does not use the forecast** alongside, and three layers: index ranking, index tiers, loss model.

**Parameters.** v1 used the `final_params` of that time (before the AU refit: w0 4.68, a 0.225, γ 0.43, old phenology table). v2 uses the `final_params` of the currently deployed `AH_new_S/final_results.json` (AU, 2026-10-19: w0 4.73, a 0.221, γ 0.453) and the current `pilot_v5/phenology_daily.csv`. Only the source of the parameters changes, with no refitting. The H tiers are the product's 1 / 2 / 4 (elevated / likely / severe, `Agents/County_Daily_Index.py`), which correspond to county wind of 19.7 / 25.9 / 34.7 m/s at mean rainfall.

**Pipeline reproduction.** With the parameters and phenology table from before AU (`final_params_v21_pre_AU`, `AU_phi0_adoption/pre_phi0_backup/pilot_v5/phenology_daily.csv`) and all inputs read from this repository, the numbers of v1 are reproduced one by one: the four external metrics of the seven wind sources are identical to `eval_daily.json` (for example the real-time analysis chain UF/IFAS 0.700, 24 h before 0.688), and the real-time analysis chain has a county wind MAE of 1.58 m/s over 2,193 storm × counties (`v1_reproduce_check.json`). The best-track reference of this directory and the county H of the deployed study table `daily_H_hazard_2004_2024.npz` over the storm windows of the 98 storms: Spearman 0.94, same-tier rate 0.98 (storm × counties with H≥1: 1,106 versus 1,112).

**Method.** The daily wind of a wind source = the county p90 of the wind field on the UTC days when the wind field of that source reaches Florida (≥10 m/s), and ERA5 gust÷1.3 on the other days (the same as v1 and as the study table). Rain is observed for all wind sources (NHC advisories contain no precipitation), so what is tested is the wind forecast. Storm window = the union of the best-track wind-field days and the wind-field days of that source. The value of a storm × county = the maximum of the daily values in the window. "L h before" = the last advisory issued at least L hours before the first appearance of ≥18 m/s in Florida. Evaluation is only on **storms that have such an advisory** (`advisory_index.csv`: 90 / 71 / 53 / 41 / 30 / 25 storms at 0 / 24 / 48 / 72 / 96 / 120 h). This includes the storms whose forecast wind field never reached Florida (6 / 7 / 7 / 6 / 8 / 15 storms), whose days fall back to ERA5÷1.3. The numbers of storms in the v1 README (84, 53, 40, 32, about 22, about 9) counted only storms whose forecast wind field reached Florida, and from 24 h on also required the best track to have counties ≥15 m/s. Bias is always source minus reference.

Pipeline: `build_advisory_index.py` → `v1_reproduce_check.py` → `eval_daily_v2.py` (→ `eval_daily_v2.json`, 68 s). `count_outside_false_alarms.py` (→ `outside_false_alarms.json`, 24 s). Shared code `v2_common.py`.

### Table A: three-layer result against the best track (all counties, strict lead time)

| Source | Storms | County ranking (H, median per-storm Spearman [quartiles]) | County wind MAE / bias (m/s) | Reported count ratio H≥1 [95%] | H≥2 | H≥4 | Total loss ratio [95%] | S Spearman across rows |
|---|---|---|---|---|---|---|---|---|
| Real-time analysis chain (τ=0) | 98 | 0.98 [0.96, 0.99] (53 storms) | 1.4 / −0.8 | 0.91 [0.86, 0.95] | 0.93 | 0.96 | 0.91 [0.86, 0.96] | 0.94 |
| Forecast, 0 h before | 90 | 0.92 [0.86, 0.98] (54 storms) | 4.0 / −0.2 | 0.96 [0.84, 1.09] | 0.96 | 0.90 | 0.86 [0.75, 1.00] | 0.88 |
| Forecast, 24 h before | 71 | 0.95 [0.82, 0.98] (45 storms) | 4.8 / −0.0 | 1.00 [0.89, 1.14] | 0.96 | 0.93 | 0.89 [0.72, 1.06] | 0.89 |
| Forecast, 48 h before | 53 | 0.88 [0.77, 0.96] (34 storms) | 6.0 / −0.5 | 0.96 [0.81, 1.14] | 0.97 | 0.87 | 0.82 [0.65, 1.01] | 0.87 |
| Forecast, 72 h before | 41 | 0.87 [0.68, 0.93] (29 storms) | 7.6 / −3.7 | 0.62 [0.43, 0.81] | 0.55 | 0.44 | 0.55 [0.38, 0.81] | 0.80 |
| Forecast, 96 h before | 30 | 0.83 [0.73, 0.91] (23 storms) | 5.6 / −2.1 | 0.85 [0.69, 0.97] | 0.82 | 0.52 | 0.66 [0.53, 0.85] | 0.86 |
| Forecast, 120 h before | 25 | 0.88 [0.78, 0.96] (16 storms) | 5.9 / −3.1 | 0.76 [0.48, 1.01] | 0.78 | 0.52 | 0.59 [0.47, 0.76] | 0.86 |
| Baseline: ERA5÷1.3 only (all 98 storms) | 98 | 0.85 [0.62, 0.94] (51 storms) | 6.4 / −6.3 | 0.46 [0.33, 0.57] | 0.44 | 0.29 | 0.45 [0.39, 0.53] | 0.79 |

Meaning of the columns: the county ranking takes the median only over storms where any wind source has counties reaching H≥1 (number of storms in brackets). County wind MAE is taken over storm × counties where any wind source is ≥15 m/s. Reported count ratio = number of storm × counties where the source reaches the tier ÷ the number where the best track reaches it (best track H≥1 / 2 / 4: 1,106 / 570 / 238, all 98 storms). Total loss ratio = Σ S_source × insured amount ÷ Σ S_best-track × insured amount, with rows being county × crop group × storm that have an insured amount (9,391 rows for the 98 storms, with a reference total of 2.49 billion USD). Intervals are from 1,000 bootstrap draws over storms.

### Table B: county-level hits and false alarms, and the ERA5 baseline on the same storms

| Source | H≥1: POD / FAR / CSI | H≥2: POD / FAR / CSI | Same tier / within one tier (union) | Underpredicted / Overpredicted | ERA5 baseline on the same storms: H≥1 CSI, count ratio, loss ratio, county wind MAE |
|---|---|---|---|---|---|
| Real-time analysis chain (τ=0) | 0.89 / 0.02 / 0.88 | 0.90 / 0.03 / 0.88 | 0.78 / 1.00 | 0.18 / 0.05 | 0.45, 0.46, 0.46, 6.4 |
| Forecast, 0 h before | 0.79 / 0.18 / 0.68 | 0.72 / 0.25 / 0.59 | 0.43 / 0.93 | 0.32 / 0.25 | 0.46, 0.46, 0.46, 6.4 |
| Forecast, 24 h before | 0.83 / 0.18 / 0.70 | 0.71 / 0.26 / 0.56 | 0.41 / 0.90 | 0.33 / 0.26 | 0.51, 0.51, 0.44, 6.5 |
| Forecast, 48 h before | 0.77 / 0.20 / 0.65 | 0.67 / 0.31 / 0.52 | 0.36 / 0.82 | 0.34 / 0.30 | 0.56, 0.57, 0.46, 6.2 |
| Forecast, 72 h before | 0.54 / 0.12 / 0.50 | 0.42 / 0.24 / 0.37 | 0.22 / 0.71 | 0.61 / 0.17 | 0.62, 0.63, 0.48, 6.1 |
| Forecast, 96 h before | 0.76 / 0.10 / 0.70 | 0.73 / 0.11 / 0.67 | 0.40 / 0.91 | 0.47 / 0.13 | 0.65, 0.66, 0.49, 5.9 |
| Forecast, 120 h before | 0.67 / 0.12 / 0.61 | 0.70 / 0.11 / 0.64 | 0.36 / 0.88 | 0.54 / 0.10 | 0.65, 0.66, 0.55, 5.1 |

POD = among the storm × counties where the best track reaches the tier, the share where the forecast also reaches it (1 − POD is the miss rate). FAR = among the storm × counties where the forecast reaches the tier, the share where the best track does not. CSI = hits ÷ (hits + misses + false alarms). "Union" = storm × counties where either wind source reaches elevated. ERA5 is a post-event analysis field that knows the true position of the storm, so it is an optimistic comparison for the forecast. The real model forecast is in Table E.

### Table C: storm level, "at least one county in Florida reaches the tier"

| Source | elevated (H≥1) hits/events, false alarms | likely (H≥2) | severe (H≥4) |
|---|---|---|---|
| Real-time analysis chain (τ=0) | 48/51, false alarms 2 | 29/31, false alarms 1 | 17/19, false alarms 0 |
| Forecast, 0 h before | 45/50, false alarms 4 | 26/31, false alarms 7 | 15/19, false alarms 0 |
| Forecast, 24 h before | 39/41, false alarms 4 | 23/27, false alarms 6 | 17/19, false alarms 1 |
| Forecast, 48 h before | 27/33, false alarms 1 | 19/22, false alarms 2 | 13/16, false alarms 2 |
| Forecast, 72 h before | 18/27, false alarms 2 | 14/17, false alarms 2 | 7/13, false alarms 2 |
| Forecast, 96 h before | 14/19, false alarms 4 | 11/12, false alarms 3 | 7/8, false alarms 1 |
| Forecast, 120 h before | 11/16, false alarms 0 | 7/10, false alarms 0 | 5/6, false alarms 0 |
| Baseline: ERA5÷1.3 only | 28/51, false alarms 0 | 16/31, false alarms 0 | 8/19, false alarms 0 |

**Out-of-sample false alarms.** The 98 storms were selected by the best track, so storms for which the forecast said Florida would be affected and which did not arrive are not in the sample. The a-deck of all 379 Atlantic systems of 2004–2024 was taken from the public NHC archive. Of the 281 outside the 98 storms, only 3 ever had an official advisory whose 34-kt wind radius at the 24–72 h forecast points touched Florida county grid points (Gamma 2005, Emily 2011, Erika 2015). Under the same criterion 64 of the 98 storms qualify, and for 54 of them the best-track wind field does reach 18 m/s on Florida grid points (59 reach it in all). This is a point criterion on the forecast wind radius and is wider than county p90 ≥18 m/s (`outside_false_alarms.json`).

### Table D: external labels (recomputed with deployed parameters, differing from v1 by no more than 0.002)

| Source | UF/IFAS agreement rate | NASS citrus | Cyclone-day AUC | RMA storm months |
|---|---|---|---|---|
| Best track | 0.695 | 0.613 | 0.972 | 0.423 |
| Real-time analysis chain (τ=0) | 0.700 | 0.603 | 0.971 | 0.430 |
| Forecast, 0 h before | 0.697 | 0.542 | 0.971 | 0.367 |
| Forecast, 24 h before | 0.688 | 0.450 | 0.953 | 0.360 |
| Forecast, 48 h before | 0.599 | 0.389 | 0.955 | 0.377 |
| Forecast, 72 h before | 0.665 | 0.529 | 0.929 | 0.330 |
| Forecast, 96 h before | 0.643 | 0.601 | 0.942 | 0.409 |
| Forecast, 120 h before | 0.639 | 0.567 | 0.961 | 0.406 |
| ERA5÷1.3 only | 0.639 | 0.575 | 0.962 | 0.407 |

### Table E: NHC forecast against model forecast (NBM gust÷1.3), 2021–2024, same lead time, same storms

| Lead time | Storms | County wind MAE: NHC / NBM / ERA5 | H≥1 count ratio: NHC / NBM / ERA5 | H≥1 CSI: NHC / NBM / ERA5 | severe storm hits: NHC / NBM | Total loss ratio: NHC / NBM / ERA5 |
|---|---|---|---|---|---|---|
| 0 h | 13 | 4.1 / 11.2 / 8.3 | 0.85 / 0.20 / 0.49 | 0.81 / 0.19 / 0.49 | 5/6 / 0/6 | 0.69 / 0.22 / 0.34 |
| 24 h | 12 | 4.9 / 12.7 / 8.2 | 0.87 / 0.11 / 0.51 | 0.80 / 0.11 / 0.51 | 5/6 / 0/6 | 0.62 / 0.16 / 0.34 |
| 48 h | 7 | 7.8 / 13.8 / 8.4 | 0.88 / 0.07 / 0.53 | 0.70 / 0.07 / 0.53 | 3/4 / 0/4 | 0.59 / 0.14 / 0.38 |
| 72 h | 6 | 5.5 / 13.7 / 8.6 | 0.91 / 0.02 / 0.48 | 0.78 / 0.02 / 0.48 | 3/3 / 0/3 | 0.75 / 0.11 / 0.35 |
| 96 h | 4 | 5.5 / 15.4 / 9.4 | 0.87 / 0.08 / 0.46 | 0.71 / 0.08 / 0.46 | 2/2 / 0/2 | 0.89 / 0.09 / 0.34 |

120 h has only 2 storms and is not listed.

### Table F: sensitivity added after the fact (policy appendix, marked as such): days on which the forecast did not place the storm in Florida do not use ERA5

In the main table, days on which the best track has a wind field and the forecast does not fall back to the ERA5 analysis field, which contains the real storm (weaker). Operationally the fallback would be a model forecast that follows the official track. Setting the county wind of these days to zero and recomputing gives a lower bound:

| Lead time | Storm days set to zero | County wind MAE (main table → set to zero) | H≥1 count ratio | H≥1 CSI | Total loss ratio |
|---|---|---|---|---|---|
| 0 h | 84 | 4.0 → 4.2 | 0.96 → 0.95 | 0.68 → 0.67 | 0.86 → 0.86 |
| 24 h | 56 | 4.8 → 5.0 | 1.00 → 1.00 | 0.70 → 0.69 | 0.89 → 0.88 |
| 48 h | 47 | 6.0 → 6.2 | 0.96 → 0.96 | 0.65 → 0.64 | 0.82 → 0.82 |
| 72 h | 46 | 7.6 → 9.3 | 0.62 → 0.56 | 0.50 → 0.45 | 0.55 → 0.53 |
| 96 h | 62 | 5.6 → 11.9 | 0.85 → 0.41 | 0.70 → 0.30 | 0.66 → 0.45 |
| 120 h | 78 | 5.9 → 18.6 | 0.76 → 0.13 | 0.61 → 0.03 | 0.59 → 0.11 |

Up to 48 h the two ways of computing are almost the same. For 96 h and 120 h most of the main-table numbers come from ERA5 and not from the forecast's skill. The official forecast reaches only 120 h, so the advisories 96 / 120 h before cannot cover the days after landfall in any case.

### Fallback rule of v1 (all 98 storms, storms without an advisory at that lead time use their first advisory)

| Lead time | H ranking median | County wind MAE | H≥1 count ratio | H≥1 CSI | Total loss ratio |
|---|---|---|---|---|---|
| 0 h | 0.92 | 4.1 | 0.95 | 0.67 | 0.86 |
| 24 h | 0.93 | 4.7 | 0.95 | 0.65 | 0.85 |
| 48 h | 0.89 | 5.4 | 0.91 | 0.60 | 0.80 |
| 72 h | 0.88 | 6.1 | 0.69 | 0.52 | 0.61 |
| 96 h | 0.88 | 5.5 | 0.77 | 0.57 | 0.66 |
| 120 h | 0.90 | 5.7 | 0.74 | 0.55 | 0.63 |

### v2 Result (against the four points of v1)

1. **The real-time analysis chain matches the best track: holds, and the magnitude is now added.** County ranking 0.98, county wind MAE 1.4 m/s, county-level CSI 0.88, and the four external metrics equal those of the best track. The magnitude is slightly lower: county wind bias −0.8 m/s, 9% fewer storm × counties reaching elevated (interval 0.86–0.95), and total loss 9% lower (0.86–0.96).
2. **The forecast is usable about one day before the first damaging wind: holds, and by the definition against the best track it can be said for two days.** At 0, 24 and 48 h before, the number of reports at each tier is comparable to the best track (H≥1 count ratio 0.96, 1.00, 0.96), county wind bias is close to zero (MAE 4.0, 4.8, 6.0 m/s), the total loss ratio is 0.86, 0.89, 0.82 (intervals all contain 1 or come close to 1), county-level CSI is 0.68, 0.70, 0.65, while the ERA5 analysis field on the same storms has only 0.46, 0.51, 0.56. Of the 19 severe storms, 17 are reported 24 h before, with 1 false alarm. The external labels drop first at 48 h (UF/IFAS 0.599, NASS 0.389), so "holds under every definition" is still one day.
3. **From three days on, track error dominates: holds.** At 72 h before, the count ratio is 0.62, the total loss ratio 0.55, the county wind bias −3.7 m/s, only 7 of 13 severe storms are reported, and county-level CSI is 0.50, lower than the ERA5 analysis field on the same storms (0.62). For 96 and 120 h see Table F, and the main-table numbers must not be cited alone.
4. **NHC is far better than NBM: holds, and the gap is larger than the county wind MAE shows.** On the storms of 2021–2024, the H≥1 count ratio of NBM is only 0.02–0.20, not one of the 6 severe storms is reported, and the total loss ratio is 0.09–0.22. For NHC these are 0.85–0.91, 5/6 and 0.59–0.89.

**What v1 did not have and v2 newly sees.** (a) The county-level same-tier rate is not high: at 0–48 h before it is only 0.36–0.43 on the union, with about 30% each underpredicted and overpredicted, and 0.82–0.93 within one tier. The forecast is accurate on "which counties, how many counties, how much total loss" and reaches only the adjacent tier for "which tier a specific county falls in". (b) The county ranking of H is high for all wind sources (ERA5 also has 0.85–0.93), because rain is the shared observed value and everyone has the large-scale wind gradient. Looking at wind only (pooled Spearman of storm × counties where any wind source is ≥15 m/s), the real-time analysis is 0.93 and 0 / 24 / 48 / 72 h before are 0.67 / 0.65 / 0.56 / 0.29. (c) Out-of-sample storm-level false alarms: only 3 storms in 21 years. (d) The county wind MAE of v1 at long lead times (9.8, 11.0, 12.6 at 72 / 96 / 120 h) is the number from using only the forecast wind field and not falling back to model wind. It is of the same order as the lower bound of Table F (9.3, 11.9, 18.6, with a different sample definition).

### Limitations of v2

- Rain is observed, so only the wind forecast is tested. Operationally the rain of forecast days is NBM, see the supplementary test at the start of this file.
- The reference is the index and loss driven by the best track and not the loss records themselves. For the agreement with loss records see Table D.
- Days without a wind field fall back to the ERA5 analysis field and not to a model forecast, so the main table is optimistic beyond 72 h (Table F).
- The NBM comparison has only 13 storms, and NBM wind was taken only on the best-track storm days.
- There are 19 severe storms and 5 UF/IFAS events. At long lead times the number of storms is small (30 storms at 96 h, 25 at 120 h) and the intervals are wide.
- The out-of-sample false alarms use the wind-radius point criterion and not county p90.
- This test has no pass or fail criterion and is a measurement. The pre-registered criterion of v1 (72 h not worse than ERA5) still does not hold, as stated in v1.

---

## v1 (2026-10-11) original record

`policy.json` was frozen before the computation. Data: official forecasts (OFCL) of the ATCF a-deck archive, 98 storms of 2004–2024 affecting Florida. The NBM archive (from 2021) serves as the model forecast baseline.
Pipeline: `build_ofcl_wind.py` (v1, whole storm at once) → `eval_sources.py`. `build_daily.py` (daily wind fields) → `eval_daily.py` (main result). `build_nbm_daily.py` → `eval_nbm.py` (NHC against NBM). The S v2.1 parameters are unchanged and not refitted.

## Two deviations from the pre-registration (both from diagnostics, old results kept)
1. The lead-time anchor changed from "the time closest to the center of Florida" to "the time of the first ≥18 m/s wind in Florida". Reason: storms such as Wilma made landfall earlier, and the forecast track at the old anchor had already missed the landfall segment (`eval_sources_closest_anchor.json`).
2. The wind field changed from "the maximum over the whole storm attached to the closest point ±1 day" to the county p90 per UTC day. Reason: the closest point computed by the forecast itself misaligns the window with the real wind and rain days (Ian). The best-track baseline was likewise changed to daily (`hurdat_daily`).

## Main result (daily, strict lead time: storms without an advisory at that lead time fall back to ERA5/1.3)
| Source | UF/IFAS agreement rate | NASS citrus | Cyclone AUC | RMA storm months |
|---|---|---|---|---|
| ERA5/1.3 only (analysis field) | 0.640 | 0.575 | 0.962 | 0.407 |
| Best track | 0.695 | 0.613 | 0.972 | 0.423 |
| NHC real-time analysis chain (tau=0 of each advisory) | 0.700 | 0.603 | 0.971 | 0.430 |
| NHC forecast, 0 h before the first ≥18 m/s | 0.697 | 0.541 | 0.971 | 0.367 |
| 24 h before | 0.688 | 0.450 | 0.953 | 0.360 |
| 48 h before | 0.601 | 0.390 | 0.955 | 0.378 |
| 72 h before | 0.666 | 0.530 | 0.929 | 0.329 |
| 96 h before | 0.644 | 0.600 | 0.942 | 0.409 |

Number of storms with an advisory at that lead time: 0 h 84, 24 h 53, 48 h 40, 72 h 32, 96 h about 22, 120 h about 9.

## Agreement of county wind speed with the best track (storm × counties, best track ≥15 m/s, strict lead time)
| | NHC MAE (m/s) | NHC H tier agreement | ERA5 analysis MAE | ERA5 tier agreement |
|---|---|---|---|---|
| Real-time analysis | 1.6 | 0.87 | 6.4 | 0.56 |
| 0 h before | 4.0 | 0.65 | 6.4 | 0.56 |
| 24 h before | 4.7 | 0.60 | 6.4 | 0.54 |
| 48 h before | 5.9 | 0.55 | 6.1 | 0.55 |
| 72 h / 96 h / 120 h before | 9.8 / 11.0 / 12.6 (sample only 35/22/10 storms) | 0.50 / 0.43 / 0.51 | 6.4 / 6.4 / 6.1 | 0.56 |

## NHC forecast against model forecast (NBM gust÷1.3), 13 storms of 2021–2024, same lead time
| Lead time | NHC MAE | NBM MAE | NHC tier agreement | NBM tier agreement | UF/IFAS NHC | UF/IFAS NBM |
|---|---|---|---|---|---|---|
| 0 h | 4.2 | 11.3 | 0.59 | 0.33 | 0.697 | 0.627 |
| 24 h | 4.9 | 12.7 | 0.55 | 0.31 | 0.688 | 0.603 |
| 48 h | 7.9 | 13.8 | 0.42 | 0.25 | 0.601 | 0.626 |
| 72 h | 5.7 | 13.7 | 0.51 | 0.29 | 0.666 | 0.624 |
| 96 h | 5.9 | 15.4 | 0.49 | 0.27 | 0.644 | 0.629 |
NBM systematically underestimates cyclone wind speed by 11–15 m/s. For Debby and Helene the county ranking under NBM is negatively correlated.

## Result and limitations
- The **pre-registered criterion** (at 72 h NHC is not worse than ERA5 on all three external metrics) **does not hold**: NASS is lower by 0.045 and AUC by 0.033. At 0 h NASS is also lower, by 0.034. Only the real-time analysis chain passes (it satisfies the criterion against both ERA5 and the best track).
- **What holds**: (1) Using the NHC advisory analysis in place of HURDAT in real time, the Spearman of county wind speed with the best track is 0.93 and the MAE 1.6 m/s, the external metrics equal those of HURDAT, and they are clearly better than model wind alone (UF/IFAS +0.06, bootstrap 95% interval +0.05 to +0.10). (2) For forecasts the NHC county wind speed is far better than NBM (MAE 4–6 versus 11–15 m/s), and UF/IFAS is higher at 0, 24, 72, 96 and 120 h and lower only at 48 h.
- **Does not hold**: that the NHC forecast is consistently better than the ERA5 analysis field on end-to-end metrics. ERA5 is a post-event analysis and not a forecast, so this comparison is unfavorable to NHC, and the real model forecast (NBM) is worse, see the table above.
- Long lead times are dragged down by track error: the forecast landfall point for Ian 24–72 h before was too far north, the ranking of the SW counties was wrong, and UF/IFAS for Ian is 0.35–0.38 (best track 0.68). The drop of NASS comes mainly from the 2022 Ian season (11 counties in that season).
- Small samples: UF/IFAS has only 5 events, the NBM comparison only 13 storms, and long lead times fewer. Differences <0.02 cannot be distinguished.
- NHC advisories contain no precipitation, and rain still uses NBM QPF or observed values.
- Not done: the intermediate 6-hourly advisories used operationally, wind-speed probability products, and track-uncertainty sampling.
