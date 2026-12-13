# Forecast rain in the hurricane index: NBM precipitation replacing observed rain (2021–2024 storms)

The design is in `policy_rain.json`. It was frozen before any result. The Monroe County treatment is a supplementary clause applied after the rainfall is read in and before the index is computed. All numbers come from `eval_rain_forecast.json`, and this table is generated from that file.
Four sources: (a) best-track wind + observed rain = reference. (b) NHC forecast wind + observed rain = the existing v2 result. (c) NHC forecast wind + NBM forecast rain = full forecast. (d) best-track wind + NBM forecast rain = rain replaced only.
Rain rule: UTC days that ended before the advisory time T use observed rain. Later days (including the day of T) use the four NBM 6-hour accumulated precipitation fields, with run = min(T, 00Z of that day), consistent with the product `_nbm_rain_day`. All 163 storm×lead×day cases were read, with no fallback and none missing (`build_nbm_rain_log.json`).

**Reproduction of (b)**: At each lead, the 87 point estimates equal those in `nbm_2021_2024.lead_L.ofcl` of `eval_daily_v2.json` one by one (number that differ: 0 h 0, 24 h 0, 48 h 0, 72 h 0, 96 h 0). The intervals differ slightly because the random number sequences differ (both are stored in `reproduction_check_b`).

## Table 1: Index and loss (against reference (a). All entries of (a) itself are 1)

| Lead | Storms | Source | County ranking (per-storm Spearman median) | H≥1 count ratio [95%] | H≥1 hits / misses / false alarms (reference count) | H≥1 CSI | severe storms hits / false alarms | Same tier (union) | Total loss ratio [95%] |
|---|---|---|---|---|---|---|---|---|---|
| 0 h | 13 | (b) forecast wind + observed rain | 0.944 | 0.847 [0.714, 0.916] | 280 / 59 / 7 (339) | 0.809 | 5/6 / 0 | 0.468 | 0.685 [0.57, 0.88] |
| 0 h | 13 | (c) forecast wind + forecast rain | 0.889 | 0.92 [0.789, 1.034] | 286 / 53 / 26 (339) | 0.784 | 5/6 / 0 | 0.427 | 0.744 [0.603, 1.001] |
| 0 h | 13 | (d) best-track wind + forecast rain | 0.988 | 1.044 [0.98, 1.126] | 330 / 9 / 24 (339) | 0.909 | 6/6 / 0 | 0.81 | 1.045 [0.977, 1.143] |
| 24 h | 12 | (b) forecast wind + observed rain | 0.959 | 0.87 [0.701, 0.984] | 275 / 55 / 12 (330) | 0.804 | 5/6 / 0 | 0.45 | 0.617 [0.467, 0.839] |
| 24 h | 12 | (c) forecast wind + forecast rain | 0.938 | 0.97 [0.839, 1.09] | 296 / 34 / 24 (330) | 0.836 | 4/6 / 0 | 0.424 | 0.657 [0.493, 0.932] |
| 24 h | 12 | (d) best-track wind + forecast rain | 0.981 | 1.064 [0.962, 1.181] | 315 / 15 / 36 (330) | 0.861 | 6/6 / 0 | 0.686 | 1.03 [0.934, 1.174] |
| 48 h | 7 | (b) forecast wind + observed rain | 0.772 | 0.878 [0.691, 0.989] | 172 / 50 / 23 (222) | 0.702 | 3/4 / 0 | 0.286 | 0.594 [0.309, 1.102] |
| 48 h | 7 | (c) forecast wind + forecast rain | 0.764 | 1.009 [0.814, 1.149] | 181 / 41 / 43 (222) | 0.683 | 4/4 / 0 | 0.347 | 0.618 [0.348, 1.066] |
| 48 h | 7 | (d) best-track wind + forecast rain | 0.978 | 1.027 [0.807, 1.186] | 202 / 20 / 26 (222) | 0.815 | 4/4 / 0 | 0.641 | 1.028 [0.899, 1.183] |
| 72 h | 6 | (b) forecast wind + observed rain | 0.871 | 0.906 [0.795, 1.032] | 142 / 28 / 12 (170) | 0.78 | 3/3 / 0 | 0.39 | 0.751 [0.401, 1.45] |
| 72 h | 6 | (c) forecast wind + forecast rain | 0.792 | 0.965 [0.818, 1.182] | 140 / 30 / 24 (170) | 0.722 | 3/3 / 0 | 0.351 | 0.687 [0.4, 1.298] |
| 72 h | 6 | (d) best-track wind + forecast rain | 0.97 | 0.929 [0.602, 1.152] | 144 / 26 / 14 (170) | 0.783 | 3/3 / 0 | 0.598 | 0.99 [0.767, 1.161] |
| 96 h (supplementary) | 4 | (b) forecast wind + observed rain | 0.887 | 0.869 [0.806, 1.0] | 101 / 29 / 12 (130) | 0.711 | 2/2 / 0 | 0.465 | 0.887 [0.72, 1.241] |
| 96 h (supplementary) | 4 | (c) forecast wind + forecast rain | 0.791 | 0.862 [0.676, 1.0] | 101 / 29 / 11 (130) | 0.716 | 2/2 / 0 | 0.482 | 0.825 [0.673, 1.192] |
| 96 h (supplementary) | 4 | (d) best-track wind + forecast rain | 0.949 | 0.954 [0.543, 1.179] | 109 / 21 / 15 (130) | 0.752 | 2/2 / 0 | 0.531 | 0.987 [0.673, 1.172] |

## Table 2: The rain itself (replaced county-days, 66 counties. Monroe has no observed rain and is not counted)

| Lead | Forecast-rain days / window days | County-days | Observed mean / NBM mean (mm) | Mean ratio | Bias (mm) | MAE (mm) | Spearman | County-days with observed ≥50 mm: observed / NBM mean | Maximum daily rain in the storm window: mean ratio / Spearman | Rain multiplier ratio (forecast ÷ observed): mean over all county-days / mean on peak days of reference H≥1 / mean on peak days of reference H≥4 |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 h | 42 / 51 | 2772 | 16.42 / 19.83 | 1.208 | 3.41 | 12.13 | 0.6 | 96.46 / 77.29 | 1.005 / 0.769 | 1.188 / 1.026 / 0.999 |
| 24 h | 49 / 51 | 3234 | 14.6 / 15.67 | 1.073 | 1.07 | 11.83 | 0.601 | 96.14 / 57.06 | 0.867 / 0.615 | 1.164 / 0.994 / 0.944 |
| 48 h | 28 / 28 | 1848 | 16.06 / 20.11 | 1.252 | 4.05 | 15.21 | 0.517 | 97.97 / 56.66 | 1.025 / 0.445 | 1.257 / 1.02 / 0.944 |
| 72 h | 24 / 24 | 1584 | 15.95 / 16.65 | 1.043 | 0.69 | 13.64 | 0.505 | 98.31 / 49.43 | 0.807 / 0.343 | 1.204 / 0.959 / 0.922 |
| 96 h | 20 / 20 | 1320 | 15.14 / 13.87 | 0.916 | -1.28 | 14.17 | 0.385 | 103.6 / 45.17 | 0.681 / 0.272 | 1.181 / 0.891 / 0.898 |

## Table 3: Sensitivity, with NBM rain also used for Monroe County

| Lead | (c) H≥1 count ratio / CSI / loss ratio | (d) H≥1 count ratio / CSI / loss ratio |
|---|---|---|
| 0 h | 0.926 / 0.779 / 0.744 | 1.056 / 0.899 / 1.045 |
| 24 h | 0.979 / 0.829 / 0.657 | 1.079 / 0.849 / 1.03 |
| 48 h | 1.014 / 0.68 / 0.618 | 1.041 / 0.805 / 1.028 |
| 72 h | 0.976 / 0.714 / 0.687 | 0.941 / 0.774 / 0.99 |
| 96 h | 0.877 / 0.706 / 0.825 | 0.969 / 0.741 / 0.987 |

## Reading the tables

- Rain replaced only (d versus a): county ranking 0.97–0.99, H≥1 count ratio 0.93–1.06, all severe storms hit with no false alarms, total loss ratio 0.99–1.05 (0–72 h). Rain enters H only through the same-day multiplier exp(a·r̃) (a = 0.221, standard deviation of log rain 0.747). Doubling the rain changes the multiplier by only about 1.23 times.
- Full forecast (c versus b): the H≥1 count ratio rises by 0.06–0.13 (more counties have false alarms), CSI changes by −0.06 to +0.03, county ranking falls by 0.01–0.08, and the total loss ratio rises by 0.02–0.06 at 0–48 h and falls by 0.06 at 72 h. At 24 h one more severe storm is missed (5/6 becomes 4/6), and at 48 h one more is hit (3/4 becomes 4/4).
- NBM rain: the county-day mean ratio is 1.04–1.25 (0–72 h), county-days with observed ≥50 mm are underestimated (mean 96–98 versus 49–77 mm), and county-days with observed <10 mm are overestimated. The county-ranking Spearman of the maximum daily rain in the storm window falls from 0.77 at 0 h to 0.34 at 72 h.
- Small sample: 13 / 12 / 7 / 6 storms and wide intervals. The 96 h lead has only 4 storms and serves as a supplement.
- Rerun: `build_nbm_rain.py` (22 s, reads the NBM archive, writes `daily_rain_nbm.csv`, not loaded into any database) → `eval_rain_forecast.py` (2 s).
