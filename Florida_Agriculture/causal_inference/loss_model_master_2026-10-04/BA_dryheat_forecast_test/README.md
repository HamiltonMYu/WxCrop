# BA. How accurate is the forecast fill of the dry-heat index

This file has two parts. **v2 (2026-11-18)** adds tier counts and the loss-model layer under the same design, and the result is taken from the v2 tables. After it comes the original text of **v1 (2026-11-17)**, which stops at the index Dz and is unchanged.

## v2 (2026-11-18): tier counts and the loss-model layer

`policy_v2.json` was frozen before any v2 number was computed. The design is the same as v1. The reference is the value computed from the fully observed series. The dates are every 5 days from April 1 to August 31 in 2021–2025 (155 dates, events not selected). The baseline is **persistence** (the series stops at d−L, which is the value the product would show without filling). Lead times are L = 1, 3, 5, 7 days.

v2 adds three layers:
1. **Tier counts**: the ratio of the county-days reported at each tier by the forecast to those of the reference, plus hits, misses and false alarms. This uses `county_date_dz.csv` of v1 directly.
2. **Loss model**: the product's S is not a function of Dz. `Agents/County_Daily_Drought._season_values` computes S per crop group from the phenology-weighted season-to-date 120-day deficit mean, the 30-day deficit of June–September and the cumulative maximum of the heat z (parameters `AP_drought_heat/fit_D_season_spei120.json["params"]`, not refitted). So S is computed from the series itself by that function: the study series up to d−L, joined to the L filled county-days written by v1 in `filled_days.csv.gz` (NBM rain, climatological PET, NBM dd32), with no new NBM reads. The insured amount is the value for that county, crop group and month in `AP_drought_heat/rma_drought_heat_county_group_month.csv.gz`, and for 2025 the same month of 2024 (the rule of the product's `_liab_shares`).
3. **End-of-season value against insurance loss**: the loss model is fitted on end-of-season values per county × crop group × year, that is S on 9/30. The dates of v1 end on 8/29, so 16 new tasks are added (September 30 of 2021–2024 × L = 1, 3, 5, 7), using the build function of v1 to read the NBM archive (`build_season_end_fill.py`, all 16 tasks hit, no missing fields, 94 s).

Pipeline: `build_season_end_fill.py` (→ `season_end_fills.csv.gz`, `season_end_dz.csv`) → `eval_forecast_fill_v2.py` (→ `eval_dryheat_forecast_v2.json`, 21 s) → `make_readme_tables_v2.py` (the tables below).

### Check (L = 0 reproduction)

- The Dz computed from the rebuilt series and `dz_ref`, `dz_nbm`, `dz_persist` of the v1 csv differ by at most 0 over all 41,540 county-days (`checks` in the json).
- The reference S obtained from the fully observed series through `_features` + `_season_values` and the S of the study table `daily_drought_2004_2026.npz` differ by at most 2.0e-8 over all 155 dates × 67 counties × 8 crop groups (the table is float32), with a mean difference of 1.2e-9. The four end-of-season dates give the same, 2.1e-8.

### Table 1: index tiers, all county-days (10,385 county-days per lead time. The reference reaches elevated or above in 1,956, likely or above in 675, severe in 26)

Count ratio = county-days reported by the source ÷ county-days of the reference. Hit, miss, false alarm, POD, FAR and CSI all refer to "reaching elevated or above". Union = county-days where either the source or the reference reaches elevated.

| L (days) | Source | Rank correlation across counties (daily median, v1) | elevated count ratio [95%] | likely count ratio | severe count (source/reference) | hit / miss / false alarm | POD | FAR | CSI [95%] | Same tier in union | Within one tier in union |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | NBM fill | 1.000 | 0.998 [0.995, 1.002] | 0.999 | 27/26 | 1950 / 6 / 3 | 0.997 | 0.002 | 0.995 [0.992, 0.998] | 0.992 | 1.000 |
| 1 | persistence | 1.000 | 0.992 [0.984, 0.999] | 0.996 | 26/26 | 1933 / 23 / 8 | 0.988 | 0.004 | 0.984 [0.976, 0.991] | 0.978 | 1.000 |
| 3 | NBM fill | 1.000 | 0.998 [0.991, 1.005] | 0.999 | 28/26 | 1936 / 20 / 17 | 0.990 | 0.009 | 0.981 [0.972, 0.989] | 0.971 | 1.000 |
| 3 | persistence | 0.998 | 0.967 [0.949, 0.983] | 0.967 | 23/26 | 1873 / 83 / 18 | 0.958 | 0.010 | 0.949 [0.933, 0.965] | 0.927 | 0.999 |
| 5 | NBM fill | 0.999 | 1.007 [0.995, 1.020] | 1.018 | 30/26 | 1923 / 33 / 46 | 0.983 | 0.023 | 0.961 [0.949, 0.972] | 0.943 | 1.000 |
| 5 | persistence | 0.994 | 0.915 [0.873, 0.952] | 0.911 | 22/26 | 1767 / 189 / 22 | 0.903 | 0.012 | 0.893 [0.852, 0.929] | 0.858 | 0.990 |
| 7 | NBM fill | 0.997 | 1.011 [0.992, 1.032] | 1.021 | 30/26 | 1909 / 47 / 68 | 0.976 | 0.034 | 0.943 [0.923, 0.960] | 0.919 | 1.000 |
| 7 | persistence | 0.989 | 0.892 [0.850, 0.930] | 0.890 | 20/26 | 1721 / 235 / 24 | 0.880 | 0.014 | 0.869 [0.826, 0.908] | 0.821 | 0.988 |

### Table 2: state level, whether a tier is reached in any county of the state, 155 dates (reference: elevated on 102 dates, likely 75, severe 8)

| L (days) | Source | elevated: hit / miss / false alarm | likely: hit / miss / false alarm | severe: hit / miss / false alarm | Share of dates with the same highest state tier |
|---|---|---|---|---|---|
| 1 | NBM fill | 102 / 0 / 0 | 75 / 0 / 0 | 8 / 0 / 0 | 1.000 |
| 1 | persistence | 101 / 1 / 2 | 75 / 0 / 0 | 8 / 0 / 0 | 0.981 |
| 3 | NBM fill | 101 / 1 / 0 | 75 / 0 / 0 | 8 / 0 / 0 | 0.994 |
| 3 | persistence | 101 / 1 / 2 | 75 / 0 / 1 | 7 / 1 / 0 | 0.968 |
| 5 | NBM fill | 101 / 1 / 3 | 75 / 0 / 1 | 8 / 0 / 0 | 0.968 |
| 5 | persistence | 94 / 8 / 3 | 69 / 6 / 1 | 7 / 1 / 0 | 0.890 |
| 7 | NBM fill | 101 / 1 / 3 | 75 / 0 / 0 | 8 / 0 / 0 | 0.974 |
| 7 | persistence | 95 / 7 / 3 | 70 / 5 / 1 | 6 / 2 / 0 | 0.897 |

### Table 3: loss model, S computed from the forecast series against S computed from the fully observed series

Loss ratio = Σ S_source·insured amount ÷ Σ S_reference·insured amount, summed over county × crop group × date (13,844 county-group-days with an insured amount). The insured-amount-weighted mean S of the reference is 3.28% (of expected seasonal production value). ΔS = S_source − S_reference, in percentage points.

| L (days) | Source | Loss ratio (insured-amount weighted) [95%] | Loss ratio (unweighted) | Rank correlation of S across county × crop group (daily median, minimum) | Weighted mean \|ΔS\| (percentage points) | Weighted mean ΔS (percentage points) | \|ΔS\| 99th percentile / maximum (percentage points) |
|---|---|---|---|---|---|---|---|
| 1 | NBM fill | 0.9998 [0.9991, 1.0004] | 0.9994 | 1.0000, 0.889 | 0.009 | -0.001 | 0.50 / 3.73 |
| 1 | persistence | 0.9816 [0.9653, 0.9925] | 0.9852 | 0.9998, 0.942 | 0.067 | -0.060 | 2.89 / 8.92 |
| 3 | NBM fill | 1.0023 [1.0003, 1.0044] | 1.0008 | 0.9998, 0.922 | 0.024 | +0.007 | 1.22 / 8.03 |
| 3 | persistence | 0.9671 [0.9494, 0.9817] | 0.9727 | 0.9990, 0.742 | 0.124 | -0.108 | 4.78 / 14.02 |
| 5 | NBM fill | 1.0050 [1.0016, 1.0081] | 1.0035 | 0.9995, 0.916 | 0.046 | +0.016 | 1.80 / 8.04 |
| 5 | persistence | 0.9447 [0.9197, 0.9637] | 0.9424 | 0.9965, 0.240 | 0.207 | -0.181 | 7.73 / 17.17 |
| 7 | NBM fill | 1.0111 [1.0060, 1.0159] | 1.0067 | 0.9982, 0.829 | 0.077 | +0.036 | 2.76 / 9.15 |
| 7 | persistence | 0.9189 [0.8866, 0.9434] | 0.9210 | 0.9928, 0.241 | 0.297 | -0.266 | 9.12 / 20.08 |

Insured-amount-weighted loss ratio by crop group:

| L (days) | Source | citrus | cotton | grain_oilseed | other_fruit | peanut | sugarcane | tobacco | vegetable |
|---|---|---|---|---|---|---|---|---|---|
| 1 | NBM fill | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.999 | 1.000 | 1.000 |
| 1 | persistence | 0.978 | 0.983 | 0.985 | 0.981 | 0.983 | 0.976 | 0.988 | 0.979 |
| 3 | NBM fill | 1.001 | 1.004 | 1.002 | 1.002 | 1.003 | 0.999 | 1.002 | 1.000 |
| 3 | persistence | 0.973 | 0.956 | 0.972 | 0.975 | 0.964 | 0.970 | 0.980 | 0.976 |
| 5 | NBM fill | 1.002 | 1.007 | 1.006 | 1.005 | 1.006 | 1.000 | 1.006 | 1.002 |
| 5 | persistence | 0.956 | 0.931 | 0.946 | 0.955 | 0.937 | 0.958 | 0.954 | 0.966 |
| 7 | NBM fill | 1.003 | 1.018 | 1.013 | 1.005 | 1.015 | 1.000 | 1.009 | 1.002 |
| 7 | persistence | 0.932 | 0.900 | 0.925 | 0.933 | 0.911 | 0.930 | 0.938 | 0.944 |

### Table 4: end-of-season value against insurance loss, 2021–2024 (412 rows of `panel_season_spei120.csv.gz`, of which 163 rows have a loss. The reference end-of-season S > 0 in all rows)

| Source of end-of-season value | Spearman with recorded d | Σ S·insured amount / Σ d·insured amount | Spearman with fully observed S | End-of-season Dz maximum / mean change | End-of-season S maximum / mean change (percentage points) |
|---|---|---|---|---|---|
| Study table | 0.5523 | 0.5453 | 1.00000 | – | – |
| Fully observed (recomputed) | 0.5523 | 0.5453 | 1.00000 | – | – |
| NBM fill L=1 | 0.5525 | 0.5455 | 1.00000 | 0.010 / 0.0001 | 0.22 / 0.003 |
| NBM fill L=3 | 0.5498 | 0.5432 | 0.99962 | 0.168 / 0.0037 | 2.80 / 0.067 |
| NBM fill L=5 | 0.5486 | 0.5423 | 0.99924 | 0.437 / 0.0060 | 3.69 / 0.098 |
| NBM fill L=7 | 0.5476 | 0.5426 | 0.99928 | 0.224 / 0.0051 | 3.49 / 0.099 |
| persistence L=1 | 0.5510 | 0.5442 | 0.99979 | 0.137 / 0.0028 | 2.41 / 0.042 |
| persistence L=3 | 0.5496 | 0.5429 | 0.99948 | 0.429 / 0.0082 | 3.16 / 0.090 |
| persistence L=5 | 0.5429 | 0.5408 | 0.99802 | 0.424 / 0.0133 | 4.69 / 0.176 |
| persistence L=7 | 0.5394 | 0.5384 | 0.99607 | 0.440 / 0.0172 | 7.53 / 0.248 |

### Result

- **Both conclusions of v1 hold under the v2 definition** (the reading rule written in advance in `policy_v2.json`, `reading_rule` in the json). A: at L = 7 the elevated count ratio of the NBM fill is 1.011 (inside the interval [0.90, 1.10]) and the loss ratio is 1.0111 (inside the interval [0.95, 1.05]). B: at all four lead times the CSI of the NBM fill is higher than that of persistence (0.995 / 0.981 / 0.961 / 0.943 versus 0.984 / 0.949 / 0.893 / 0.869), and the loss ratio is closer to 1 (deviation 0.0002 / 0.0023 / 0.0050 / 0.0111 versus 0.0184 / 0.0329 / 0.0553 / 0.0811).
- **Tiers**: the NBM fill reports each tier almost as often as it actually occurs, with an elevated count ratio of 0.998–1.011 and likely 0.999–1.021. Misses and false alarms are roughly symmetric and grow with lead time: at L = 7, of 1,956 county-days that should be reported, 47 are missed and 68 are false alarms. Persistence systematically under-reports, with a count ratio of 0.892 at L = 7 and 235 misses. At state level the NBM fill hits all 8 severe dates and all 75 likely dates at all four lead times, with no severe false alarm. Persistence at L = 7 misses 2 severe dates and 5 likely dates.
- **Loss model**: the total loss of the NBM fill is too high by 0.0% (L = 1) to +1.1% (L = 7), in the direction of the dry bias of NBM precipitation recorded in v1. Persistence is too low by 1.8% to 8.1%. The daily median rank correlation across county × crop group is ≥ 0.998. Change of S for a single county group: insured-amount-weighted mean 0.01–0.08 percentage points, 99th percentile 0.5–2.8 percentage points, maximum 9.1 percentage points (L = 7). Cotton and peanut are affected most (loss ratio at L = 7 of 1.018 and 1.015), and citrus, vegetable and sugarcane stay within 1.003.
- **Against insurance loss**: after the last 7 days of the end-of-season value are replaced by the forecast, the Spearman correlation with recorded loss changes from 0.5523 to 0.5476, and for persistence to 0.5394. The mean change of end-of-season S is 0.10 percentage points and the maximum 3.5 percentage points. The mean change of end-of-season Dz is 0.005 and the maximum 0.22 (maximum 0.44 at L = 5). The forecast fill does not weaken the ranking of recorded loss by the loss model.

### Limitations

- The severe tier has only 26 reference county-days and 8 reference dates. The NBM fill has 4 false-alarm severe county-days at L = 5 and 7 (30 versus 26), and the interval of the count ratio is wide ([0.94, 1.35]).
- Σ S·insured amount / Σ d·insured amount = 0.545 in Table 4 is for the subset of the four seasons 2021–2024. On the same basis over all 2,027 rows of 2004–2024 it is 1.026, and by year it ranges from 0.46 to 3.0 (0.46–0.52 for 2022–2024). This column serves to compare the sources, whose differences are within 0.007, and is not a test of the model's total.
- The daily median of the rank correlation in Table 3 is very high, and a few dates are low. The minima of the NBM fill are all in early April (2021-04-01 for L = 1, 3, 5, and 0.829 at 2024-04-01 for L = 7. Of the 9 dates below 0.95 at L = 7, 8 are in April), when the season has just begun and S is very small in all counties. The minimum of persistence, 0.24, is on 2022-06-05: when the series stops at the end of May, the short-term deficit and heat terms that count only from June are missing entirely. The NBM fill has 19 dates skipped because S is identical in all county groups with an insured amount (persistence 24–29), and the json records the number of dates for each.
- The insured amount is used only as a weight, taken for that county and crop group at the month of the date. County groups with no insured-amount record have zero weight, and the unweighted loss ratio is listed in Table 3 for comparison.
- Not done: real future forecasts after today (the archive cannot check them), cycles other than 12Z, and dollar conversion.
- No metric was adjusted after the fact, and there is no deviation from `policy_v2.json`.

---

The following is the original text of v1 (2026-11-17), unchanged.

# BA. How accurate is the forecast fill of the dry-heat index (2026-11-17)

`policy.json` was frozen before any NBM field was read. The question: for days not yet published and for the next 7 days, the product fills the county-day series with NBM precipitation, NBM maximum temperature and climatological PET (`Agents/County_Daily_Drought._extension` → `Agents/Hazard_Layers._gm_extended`). How much worse are the county dry-heat index Dz and its tiers obtained this way than a series that uses only gridMET observations? Lead times L = 1, 3, 5, 7 days.

Data and method:
- Reference: the study series `AP_drought_heat/county_daily_2003_2026.csv.gz` (gridMET field grid-point county means) → the product's `_features` + `_season_values`, without filling. On 155 test dates it differs from Dz_season of the study table `daily_drought_2004_2026.npz` by at most 5.7e-7.
- Forecast: NBM archive (noaa-nbm-grib2-pds), the 12Z cycle of day d−L (all 620 tasks hit, none fell back by 6 hours). Daily rain = four 6-hour APCP, Tmax = 12-hour TMAX ending at 00Z of the next day, PET = 2004–2024 pentad climatology, consistent with the product's rules. All tasks have the source "NBM Tmax | NBM rain | climatological PET", with no climatology fallback.
- Simulation of the deployed path: the study series up to d−L, then a call to the product's `_extension(d−L+1, d)`, with `_GridMet.series` truncated to d−L, `_utc_today()` set to d and `_NBM.get_many` pointed at the archive cycle, all in-process. No Agents code was changed and nothing was written to runtime/.
- Dates: every 5 days from April 1 to August 31 in 2021–2025, 155 dates × 67 counties × 4 lead times = 41,540 county-days.
- Comparison: **persistence** (no fill, the series stops at d−L, the season value computed for d), that is the value the product would show without filling.

Pipeline: `build_forecast_fill.py` (→ `county_date_dz.csv`, `filled_days.csv.gz`, `build_info.json`) → `eval_forecast_fill.py` (→ `eval_dryheat_forecast.json`).

## Main result: county Dz and tiers (all county-days. Tiers: baseline <1.34, elevated 1.34–1.77, likely 1.77–2.78, severe ≥2.78)

| L (days) | Source | Dz MAE | Dz bias | Daily Spearman across counties (median) | Same-tier rate [95% bootstrap] | Underpredicted | Overpredicted |
|---|---|---|---|---|---|---|---|
| 1 | NBM fill | 0.002 | −0.001 | 1.000 | 0.999 [0.998, 0.999] | 0.001 | 0.001 |
| 1 | persistence | 0.015 | −0.012 | 1.000 | 0.996 [0.994, 0.997] | 0.003 | 0.001 |
| 3 | NBM fill | 0.006 | +0.001 | 1.000 | 0.994 [0.992, 0.996] | 0.003 | 0.003 |
| 3 | persistence | 0.028 | −0.019 | 0.998 | 0.986 [0.981, 0.990] | 0.011 | 0.003 |
| 5 | NBM fill | 0.014 | +0.003 | 0.999 | 0.989 [0.986, 0.992] | 0.004 | 0.007 |
| 5 | persistence | 0.057 | −0.044 | 0.994 | 0.973 [0.964, 0.981] | 0.024 | 0.003 |
| 7 | NBM fill | 0.022 | +0.006 | 0.997 | 0.984 [0.980, 0.988] | 0.006 | 0.010 |
| 7 | persistence | 0.077 | −0.060 | 0.989 | 0.966 [0.955, 0.975] | 0.030 | 0.004 |

County-days with a reference tier ≥ elevated (1,956, 18.8%):

| L (days) | Source | Dz MAE | Same-tier rate [95% bootstrap] | Underpredicted | Overpredicted |
|---|---|---|---|---|---|
| 1 | NBM fill | 0.003 | 0.994 [0.990, 0.997] | 0.005 | 0.002 |
| 1 | persistence | 0.009 | 0.982 [0.973, 0.989] | 0.016 | 0.002 |
| 3 | NBM fill | 0.009 | 0.979 [0.970, 0.987] | 0.015 | 0.006 |
| 3 | persistence | 0.030 | 0.936 [0.911, 0.954] | 0.059 | 0.005 |
| 5 | NBM fill | 0.018 | 0.965 [0.953, 0.975] | 0.022 | 0.013 |
| 5 | persistence | 0.085 | 0.868 [0.825, 0.906] | 0.126 | 0.006 |
| 7 | NBM fill | 0.027 | 0.951 [0.936, 0.965] | 0.032 | 0.017 |
| 7 | persistence | 0.106 | 0.831 [0.780, 0.872] | 0.159 | 0.010 |

Tier cross table at L = 7 (rows: reference tier, columns: NBM fill tier): baseline 8361/68/0/0. elevated 47/1206/28/0. likely 0/14/630/5. severe 0/0/1/25. All county-days that change tier differ by only one tier. The 99th percentile of |ΔDz| is 0.26 and the maximum 0.69.

## Forecast skill of the filled days themselves (NBM county-day values against the study series, by day after publication)

| Day h | County-days | Daily rain MAE (mm) | Daily rain bias (mm) | Observed daily rain mean (mm) | Daily rain Spearman | dd32 MAE (°C·d) | dd32 bias | Observed dd32 mean | Climatological PET MAE (mm) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 41,540 | 4.46 | −0.36 | 5.52 | 0.737 | 0.36 | −0.03 | 1.01 | 0.66 |
| 2 | 31,155 | 4.77 | −1.53 | 5.53 | 0.642 | 0.40 | −0.04 | 1.02 | 0.66 |
| 3 | 31,155 | 4.78 | −1.90 | 5.48 | 0.611 | 0.46 | −0.05 | 1.01 | 0.65 |
| 4 | 20,770 | 5.11 | −1.98 | 5.52 | 0.562 | 0.50 | −0.04 | 1.04 | 0.65 |
| 5 | 20,770 | 5.31 | −1.92 | 5.55 | 0.529 | 0.55 | −0.04 | 1.03 | 0.66 |
| 6 | 10,385 | 5.46 | −2.43 | 5.81 | 0.486 | 0.59 | −0.05 | 1.06 | 0.66 |
| 7 | 10,385 | 5.74 | −2.27 | 5.81 | 0.428 | 0.65 | −0.03 | 1.00 | 0.66 |

Sums of the L filled days in the window (the quantities that enter the 120/30-day balance): L=1 rain sum MAE 4.5 mm, bias −0.5 (observed mean 5.8). L=3 10.5 / −3.7 (16.9). L=5 16.5 / −7.4 (27.5). L=7 21.9 / −12.7 (38.7), Spearman 0.66–0.75. dd32 sum MAE 0.35 / 1.06 / 1.76 / 2.39 °C·d, bias −0.04 to −0.30.

## Result and limitations
- **Index level**: the county Dz from the NBM fill is almost identical to the fully observed value. At L=7 the MAE is 0.022 (the tier width of Dz is 0.43–1.0), the same-tier rate is 98.4% and 95.1% for county-days at elevated or above. Tier changes are only by one tier. The reason is stated in the policy: Dz is the mean of the season-to-date 120-day deficit, of which 7 days are only a small part, plus the cumulative maximum of the 30-day heat z.
- **The fill beats persistence**: at every lead time the MAE of the NBM fill is only 1/3–1/4 of persistence. The same-tier rate for county-days at elevated or above at L=7 is 95.1% versus 83.1%, and persistence is always too low (underprediction rate 0.159), because stopping at d−L misses the cumulative maximum of heat and short-term deficit in June–September.
- **Input level**: NBM daily rain has a dry bias against the county mean, from day 2 after publication −1.5 to −2.4 mm per day (observed mean about 5.5 mm, an underestimate of about 30%), and the daily Spearman falls from 0.74 to 0.43. The dd32 bias of the maximum temperature is very small (−0.03 to −0.05 °C·d, MAE 0.36–0.65). The dry bias of rain makes Dz slightly high (bias +0.006 at L=7, overprediction rate 1.7% against underprediction 3.2% for county-days at elevated or above). This is a predictability problem of summer convective rain and not a problem of product code. No rain bias correction is applied in the product.
- Not done: an end-to-end test against insurance loss (the fill changes only ≤7 days of a season, and the loss test of season values is in AP_drought_heat). A forecast of the real next 7 days (after today) cannot be checked with the archive. Only the 12Z cycle was tested.
- This test has no pre-registered pass/fail criterion and is a measurement. No metric was adjusted after the results were seen.

Run: building 620 tasks takes 521 s (10-thread HTTP Range reads, about 12,400 NBM fields), evaluation <1 min, cost $0. `county_date_dz.csv` (7.3 MB) and `filled_days.csv.gz` (5.1 MB) are intermediate results and are not committed to the repository.
