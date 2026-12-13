# AH. New hurricane index S_storm (2026-10-09)

`policy.json` is frozen first (the v2 exposure-shape fit is a declared deviation). Scripts: `fit_new_S.py` (v1, fixed exposure shape) → `fit_results.json`. `fit_new_S_v2.py` (fits the exposure shape, adds a "measured wetness only" variant) → `fit_results_v2.json`. `final_fit_and_daily.py` (final form, daily series) → `final_results.json`, `daily_S_storm_2004_2024.npz` (67 counties × 7,671 days × 8 crop groups), `panel_with_S.csv.gz`.

## Formula

$$S_g(c,t) = 1-\exp\!\big(-\eta_g\big),\qquad
\eta_g = \theta_g\;\varphi_g(t)^{\gamma}\;R(w)\;e^{a\,\tilde r}$$

$$R(w)=\Big(\frac{(w-w_0)_+}{15}\Big)^{\rho}$$

| Term | Meaning | Value | Source |
|---|---|---|---|
| $S_g$ | Expected loss fraction of crop group g (insurance scale. Divide by κ=1.65 for the production scale) | 0–1 | — |
| $R(w)$ | Wind exposure: the part of the county p90 sustained wind speed above $w_0$, normalized by 15 m/s and raised to a power | $w_0$=10 m/s, $\rho$=1.61 | Fit (AB exposure-response: zero below 18 m/s, accelerating after) |
| $\varphi_g(t)$ | Phenology weight, share of field value | 0.02–1, $\gamma$=0.46 | Crop calendar. Same order as η≈0.3 in U1 |
| $\theta_g$ | Crop vulnerability | citrus 0.123, cotton 0.210, tobacco 0.156, vegetables 0.125, peanut 0.091, other fruit 0.040, grain and oilseed 0.022, sugarcane 0.002 | Fit. Same ordering as the DiD group effects |
| $e^{a\tilde r}$ | Rain amplification of wind damage: daily maximum rainfall of the same storm (log, standardized) | $a$=0.209 (23% amplification per SD) | AB §6. Permutation p=0.00 (null 95th percentile 0.105) |
| County display | $S_c=\sum_g V_g S_g/\sum_g V_g$, $V_g$ is the FSAID field value. A parcel takes the $S_g$ of its crop group | — | — |

Reading: $\eta$ is the "effective wind-damage exposure". Wind sets its size, and rain, phenology and crop set the sensitivity. $1-e^{-\eta}$ turns it into a loss fraction not exceeding 1, the same form as U1. Of the four effect modifiers, **three enter the formula** (wind×rain, wind×phenology, wind×crop group).

## Why the wetness term is not in the formula

| Variant | Wetness variable | $b$ | Permutation p |
|---|---|---|---|
| v1 | Measured wells (counties with wells), otherwise a rain-driven proxy | −0.055 | 0.85 |
| v2 | Same as above, exposure shape fitted | −0.007 | 0.56 |
| v2 | Measured wells only, multiplier 1 for the other counties | +0.013 | 0.48 (null 95th percentile 0.174) |

Wind × measured water level holds in the DiD of AD §3 (13 counties, +0.068). In the statewide index fit, however, the signal is swamped by the 80% of county-months without wells, and even the measured-only variant cannot detect it. So $S_{storm}$ contains no wetness term. The measured water-level anomaly stays on the map as an **observation overlay** for storm months and does not enter the formula.

## Leave-one-year-out validation (Florida county × crop group × month, 2004–2024, 1,837 storm-month rows with w≥18)

| Metric | Old equal-weight four-factor S | Wind only (a=0) | **S_storm** | Monthly maximum of the daily series |
|---|---|---|---|---|
| Storm-month Spearman | 0.351 | 0.361 | **0.394** | **0.425** |
| Storm-month total ratio | — | 1.022 | 1.021 | 1.017 |
| Top 20 county-months within a factor of 2 | — | 0.85 | 0.85 | — |
| Exposure-tier calibration 18–25 / 25–33 / 33–42 / ≥42 | — | 0.96 / 1.27 / 0.84 / 1.04 | 0.94 / **1.32** / 0.85 / 1.03 | — |
| Total ratio by group | — | — | citrus 1.12, cotton 0.99, vegetables 0.84, peanut 0.80, grain 0.75 | — |

All-month Spearman: new 0.202, old 0.144. By year: major years 2004 0.98, 2005 1.06, 2017 0.79, 2018 0.86, 2022 1.24, 2024 0.67. Minor years (2008, 2013) have distorted ratios, as expected.

## Daily product
(From 2026-12-09 the daily table uses per-day wind, see "2026-12-09 daily table switched to per-day wind" at the end. What follows is the rule at the time.) `daily_S_storm_2004_2024.npz`: w_day = max(county p90 exposure within ±1 day of the HURDAT storm day, ERA5 daily maximum gust). $\tilde r$ uses the same standardization constants applied to daily rainfall. Phenology is by day. Examples (citrus S / vegetable S / wind): Irma 2017-09-10 Collier 0.65/0.37/50.6, Ian 2022-09-28 Sarasota 0.86/0.70/64.7 and DeSoto 0.81/0.64/62.8, Milton 2024-10-10 Pinellas 0.57/0.44/48.6. County-days with citrus S>0.01 are 6.2%.

## Failures and limitations
- The 25–33 m/s tier overestimates by 1.32, exceeding the policy limit of 1.25. The wind-only variant is also 1.27. This is a bias of the parametric wind field in this tier and not a formula problem. U1/H1 behave the same.
- The wetness term is not included, see above.
- The h and d of the old S are removed. The old S has no crop or phenology terms, so the comparison is on ranking only.
- The daily $\tilde r$ uses the same standardization constants as the monthly fit. The multiplier on non-storm days is slightly below 1. It has no effect on storm days.
- Map integration is not done yet. It needs a new provider that outputs by crop group, county level weighted by FSAID value, and displays the measured wetness layer separately from S.

## External check one: StormEvents event detection (`stormevents_detection_check.json`, 2026-10-09)

The new S has not seen StormEvents. County × day, 2004–2024, AUC:

| Event class | Old equal-weight S | Wind only | **New S (wind-rain core)** | Share of events among the new S top 1% county-days (old / new) |
|---|---|---|---|---|
| Tropical cyclone | 0.913 | 0.946 | **0.978** | 0.12 / **0.24** |
| Flood (non-cyclone) | 0.894 | 0.613 | 0.636 | 0.19 / 0.11 |
| Non-cyclone high wind | 0.803 | 0.621 | 0.619 | 0.07 / 0.10 |
| Freeze (control) | 0.282 | 0.482 | 0.495 | 0 / 0 |

Detection of cyclones by the new S is higher than the old S and the AA logistic regression (0.958), and the hit rate in the top 1% county-days doubles. For non-cyclone flood and high wind it is clearly below the old S, because by design the new S is zero when wind is below 10 m/s and rain acts only as an amplifier. This is exactly the "hurricane only" scope and not a defect. Non-cyclone events belong to another axis.

## External check two: NASS county citrus yield loss (production scale, not insurance) (`external_checks_nass_ufifas.py` → `external_checks.json`)

G table, 110 county × season (seasons 2005, 2006, 2017, 2018, 2019, 2023, 2024, 2025), d_prod = county yield loss rate relative to the previous season. S is the daily maximum of citrus S within that season's hurricane season (June–November).

| Predictor | Spearman with d_prod |
|---|---|
| **New S (citrus)** | **0.627** |
| Wind only (season maximum p90) | 0.645 |
| RMA inverted d (the label itself) | 0.653 |

Agreement of S with production loss is comparable to that of the RMA label itself. Magnitude: among county-seasons with S>0.05, the median ratio of S/κ (κ=1.65) to d_prod is **1.01**, so the values match after conversion to the production scale. Per-season correlations fluctuate between −0.75 and 0.78 with only 9–19 counties per season, so no conclusion is drawn.

## External check three: UF/IFAS county × event reported loss rates (`ufifas_county_event_vs_S.csv`)

237 county × event records (Ian 2022, Idalia 2023, Debby/Helene/Milton 2024), loss rate = reported crop loss ÷ census crop sales. S takes the daily maximum per crop group within the event window, weighted by that county's RMA insured amount in that year (the maximum crop group is also reported). The old S is the four-factor event score of ipwt.

| Event | n | New S Spearman (weighted / maximum group) | Old S Spearman | County-pair concordance new / old |
|---|---|---|---|---|
| Ian | 51 | 0.53 / **0.71** | — | **0.69** / 0.50 |
| Idalia | 45 | 0.25 / 0.54 | 0.47 | 0.58 / 0.67 |
| Debby | 41 | 0.50 / 0.63 | 0.35 | 0.67 / 0.61 |
| Helene | 49 | 0.52 / 0.51 | 0.59 | 0.69 / 0.70 |
| Milton | 51 | 0.73 / **0.80** | 0.63 | **0.77** / 0.72 |
| Pooled 237 records (across events) | | 0.42 | 0.48 | **0.65** / 0.50 |

The new S is better on Ian, Debby and Milton, equal on Helene, and worse on Idalia (Idalia is dominated by field crops and excess wetness, and the new S gives low field-value weight to the Big Bend farmland). The cross-event county-pair concordance rises from near random (0.50) for the old S to 0.65, which shows that the new S has a common scale. Note that the UF/IFAS county figures are themselves reported estimates extrapolated with weather indices and not independent measurements, so this check is less independent than NASS.

## Summary of external checks
The new S is fitted only on RMA. On three label types it has not seen: StormEvents cyclone detection AUC 0.978 (old 0.913). NASS citrus production loss Spearman 0.63 (comparable to 0.65 for the RMA label itself), and an S/κ to d_prod magnitude ratio of 1.01. UF/IFAS county reports cross-event concordance 0.65 (old 0.50).

## Correction: fair comparison with the old S recomputed on the same basis (`external_checks_old_S.py` → `external_checks_old_S.json`, 2026-10-09)

The previous section used the ipwt event score for the old S (the score in `predictions.csv.gz`, the sum of county-day S within the event window, with a different input basis). That is not a quantity from the same source and window as the new S. Here the old equal-weight four-factor S is recomputed directly from `daily_factors.npz` with the same window (window maximum and window mean), so the comparison is fair.

| Check | Old S (recomputed from the same source) | New S |
|---|---|---|
| NASS citrus d_prod Spearman (110 county-seasons) | 0.577 (season maximum) / 0.498 (season sum) | **0.627** |
| UF/IFAS Ian | 0.56 | **0.71** |
| UF/IFAS Milton | 0.70 | **0.80** |
| UF/IFAS Debby | 0.48 | **0.63** |
| UF/IFAS Helene | **0.69** | 0.51 |
| UF/IFAS Idalia | **0.57** | 0.54 |
| UF/IFAS cross-event county-pair concordance | 0.660 | **0.686** |
| UF/IFAS cross-event Spearman | 0.457 | **0.508** |
| StormEvents cyclone AUC | 0.913 | **0.978** |
| StormEvents non-cyclone flood / high wind AUC | **0.894 / 0.803** | 0.636 / 0.619 (not covered by design) |

The result is revised to: the new S is **modestly** better than the old S on three types of external labels (NASS +0.05, UF/IFAS cross-event +0.03, cyclone detection +0.07), and is worse than the old S on the two events dominated by excess wetness and field crops, Helene and Idalia. The "0.50 → 0.65" written in the previous section compared against an event score on a different basis and does not hold, so this section prevails. The substantive advantage of the new S is not in ranking magnitude. It is that the new S **carries a scale** (the S/κ to NASS production loss magnitude ratio is 1.01, while the old S has no scale) and is **structurally interpretable**.

## After lowering the h and d weights of the old S (`external_checks_reweighted_old_S.py` → `external_checks_reweighted_old_S.json`, 2026-10-09)

S_rw = (1+w)^aw (1+r)^ar (1+h)^ah (1+d)^ad − 1. The exponents are the AA StormEvents logistic regression coefficients normalized to sum to 4 (1.90 / 1.57 / 0.30 / 0.23) and are not fitted on these labels. Also tried keeping only w and r, and keeping only w.

| Variant | NASS citrus Spearman | UF/IFAS cross-event concordance | UF/IFAS Helene / Idalia | StormEvents cyclone AUC |
|---|---|---|---|---|
| Old S equal weight | 0.577 | 0.660 | 0.69 / 0.57 | 0.907 |
| Old S, StormEvents weights | 0.569 | 0.674 | **0.74 / 0.67** | 0.941 |
| Only w, r equal weight | 0.550 | 0.678 | 0.75 / 0.68 | 0.935 |
| Only w | 0.592 | 0.603 | 0.15 / 0.42 | 0.946 |
| **New S** | **0.627** | **0.686** | 0.51 / 0.54 | **0.978** |

Reading: lowering h and d (or removing them) improves the old S on all five UF/IFAS events, brings the cross-event concordance close to the new S (0.674–0.678 vs 0.686), and exceeds the new S on Helene and Idalia. It helps little for NASS and cyclone detection. Keeping only w collapses to 0.15 on Helene, which proves that the rain term is indispensable for excess-wetness events. So the problem of the old S is indeed mainly the equal-weight amplification of h and d. After removing them, the ranking gap between the old S and the new S shrinks to 0.01–0.05, and what remains of the new S advantage is the scale, the crop/phenology terms and cyclone detection. The gap on Helene and Idalia suggests that the rain amplification of the new S (a=0.21) is weak for events dominated by excess wetness.

## v3: adding an independent rain exposure and a citrus fruit-bearing curve (`policy_v3.json`, `fit_new_S_v3.py` → `fit_results_v3.json`, `v3_gate_diag.py`, 2026-10-09)

Formula: eta = theta_g · phi^gamma · [ R(w)·e^{a r̃} + c·R_r(r)·1(storm in county) ], R_r = (r − r0)_+ / 50, r is the daily maximum rainfall. Citrus variant: phi changes from constant 1 to a fruit-bearing curve (0.4 on July 1 rising linearly to 1.0 on October 1, held until June 1, then dropping back). 14 parameters, leave-one-year-out, c tested by permutation.

| | v2 (current) | v3 | v3 + citrus curve |
|---|---|---|---|
| RMA leave-one-year-out storm-month Spearman | 0.394 | **0.407** | 0.406 |
| Exposure tiers 18–25 / 25–33 / 33–42 / ≥42 | 0.94 / 1.32 / 0.85 / 1.03 | 0.89 / 1.40 / 0.86 / 1.02 | 0.88 / 1.40 / 0.84 / 1.01 |
| Permutation: c | — | 0.18, null 95th percentile 0.14, p=0.00 | — |
| NASS citrus Spearman | 0.627 | 0.626 | 0.616 |
| S/κ to d_prod magnitude ratio | 1.01 | 1.00 | 1.06 |
| UF/IFAS cross-event concordance | 0.686 | 0.686 | 0.689 |
| UF/IFAS Helene / Idalia | 0.51 / 0.54 | 0.49 / 0.56 | 0.52 / 0.60 |
| StormEvents cyclone AUC | 0.978 | 0.959 | 0.962 |

v3 parameters: a drops from 0.21 to 0.08 (the role of rain shifts to the independent exposure term), c=0.18, r0 hits the lower bound 20 mm, w0=14.7, rho=1.45.

**Acceptance under policy_v3: v3 does not pass.** c exceeds the permutation null and the internal RMA ranking improves, but all external labels are flat: NASS unchanged, cross-event concordance unchanged, Helene does not improve (0.49), and cyclone AUC falls from 0.978 to 0.959 (below the 0.97 line). The citrus curve improves slightly on UF/IFAS, but NASS citrus falls from 0.627 to 0.616, so it is not adopted under its adoption rule.

**Gate diagnostic** (post hoc, marked as such): widening the "storm in county" gate of the rain exposure from ±1 day to ±3 days or removing it entirely leaves Helene at 0.49, and NASS and concordance unchanged. The Helene gap is not caused by the gate cutting off the rain. It is more likely that the HURDAT parametric wind field has a biased county ranking in the Big Bend for this fast-moving large storm, while the old S used ERA5 gusts. This is a wind source problem and not a formula problem, and is left for the wind source comparison.

**Decision**: S_storm keeps the v2 form (wind exposure × rain amplification × phenology × crop). The independent rain exposure is supported on insurance labels and gives no gain on external labels. It is recorded as an alternative. The citrus fruit-bearing curve is not adopted.

## Wind source comparison and wind rule update for the daily product (`wind_source_check.py` → `wind_source_check.json`, `wind_source_check_2.json`, 2026-10-09)

Parameters are fixed at v2 and only the source of the daily wind changes. The medians of the HURDAT county p90 and the ERA5 daily maximum gust at storm grid points are 22.9 and 15.6 m/s respectively, with a Spearman of only 0.32. ERA5 is severely low in the cyclone core and its county ranking disagrees with the parametric wind field.

| Wind rule | RMA storm-month Spearman / total ratio | NASS citrus | UF/IFAS cross-event concordance | Helene | Cyclone AUC |
|---|---|---|---|---|---|
| HURDAT only | 0.394 / 0.94 | 0.636 | 0.701 | 0.62 | 0.917 |
| ERA5 only | 0.405 / 0.68 | 0.577 | 0.640 | 0.26 | 0.952 |
| max(HURDAT, ERA5) (original rule) | 0.425 / 1.02 | 0.627 | 0.686 | 0.51 | 0.980 |
| Mean of the two / geometric mean | 0.426 / 0.81 | 0.622 | 0.682 | 0.38 | 0.977 |
| **HURDAT on storm days, ERA5 on other days** (±1 day) | 0.424 / 0.97 | **0.636** | **0.701** | **0.62** | 0.979 |

The original max rule lets ERA5 outer-band gusts override the parametric wind field inside the storm window, which scrambles the county ranking. This is how Helene drops from 0.62 to 0.51. After changing to "days on which the county has a HURDAT exposure (nearest point ±1 day) use HURDAT only, other days use ERA5", all external metrics reach or exceed the original rule and the internal RMA metric is flat. **The daily product has been rebuilt under this rule** (the old file is kept as `*_maxfusion_superseded.npz`). This is a wind source rule and not a fitted parameter. It was compared only on external labels and was not refitted. It is a post hoc choice and is marked as such.

## Wind rule supplement: converting non-storm-day gusts to sustained wind (`gust_factor_check.json`, 2026-10-09)

HURDAT gives sustained wind and ERA5/HRRR give gusts. The daily product used to feed gusts directly into R(w), which is fitted on sustained wind, on non-storm days. This changes to non-storm-day gust ÷ 1.3. Effect: NASS 0.636, UF/IFAS 0.701 and Helene 0.62 are unchanged. Cyclone AUC 0.979 → 0.973. The share of non-storm days in the total citrus S goes from 65% to 27%, and county-days with S>0.01 on non-storm days from 4.9% to 1.1%. **The daily product has been rebuilt accordingly** (old file `*_gust_uncorrected_superseded.npz`). Final wind rule: on storm days (nearest point ±1 day) the HURDAT county p90 sustained wind. On other days the ERA5 (historical) or HRRR (real time) daily maximum gust ÷ 1.3.

## External check four: all other available label sets (`external_checks_remaining.py` → `external_checks_remaining.json`, 2026-10-09)

| Label set | Unit | Result for S | Comparison | Reading |
|---|---|---|---|---|
| FSA disaster program payments (ELAP/ERP/NAP/TAP/WHIP, county × program year, 2010–2025) | 1,300 county-years, S is the hurricane-season maximum, payments are the current year plus the next year | Spearman over all years 0.26. **2017 0.62, 2022 0.50, 2020 0.36**, years without hurricanes ≈0 or negative | — | Payments are not only due to hurricanes (freeze, drought, NAP). The signal appears only in hurricane years. Direction is correct |
| NASS five-state field crop county yields (L, cotton/peanut/corn/soybean) | 5,462 county-crop-years, exposure ≥18 m/s, wind-only S (no rain), September phenology | **0.10**. Cotton 0.20, peanut −0.01, soybean −0.02 | Exposure 0.07, RMA label 0.23. S/κ to d_prod magnitude ratio 0.52 | County yields of field crops respond weakly to wind by nature (known for term L). The gap between S and the label itself is small. Magnitude underestimated by half |
| FSA TAP tree payments (citrus, county × program year) | 429 | 0.10 | Exposure 0.22 | S is worse than bare wind exposure. Tree loss needs no rain amplification and e^{a r̃} is noise here. Citrus phenology is constant at 1 and has no discriminating power |
| Nine-state RMA hurricane-cause d (I, county × group × month, storm rows) | 14,867 | Spearman by state: GA 0.42, FL 0.40, AL 0.35, SC 0.17, LA 0.18, TX 0.17, MS 0.14, NC 0.11, VA 0.07 | Regional wind model fitted in that state: GA 0.46, FL 0.44, AL 0.49, SC 0.44, NC 0.34, TX 0.45 | Florida parameters transfer to GA/AL with almost no loss and to SC/NC/TX with large loss (different crops and phenology, NC is flood-dominated) |
| Locked confirmation set | Michael-GA 2018-10 (260) | Spearman **0.69**, total ratio 0.70 | — | Passes on ranking, magnitude underestimated by 30% |
| | Helene-GA 2024-09 (256) | 0.54, total ratio 1.01 | — | Passes |
| | Helene-NC 2024-09 (138) | **−0.20**, total ratio 0.11 | — | Fails: the Helene losses in NC are mountain flooding and not wind |

By now S_storm has been run on all label sets the project holds: RMA Florida leave-one-year-out, RMA nine states and the confirmation set, NASS citrus, NASS five-state field crops, UF/IFAS county × event, FSA payments, FSA TAP, and StormEvents detection. Passed: Florida RMA, NASS citrus, UF/IFAS, StormEvents cyclone, GA/AL among the nine states, Michael-GA, Helene-GA, and FSA payments in hurricane years. Weak or failed: five-state field crop yields (the label itself is weak), TAP (the rain multiplier is noise for trees), SC/NC/TX/VA transfer, and Helene-NC (flooding).

## 2026-10-10: core changed to the dynamic-pressure law (v2.1)
See `AM_hazard_H/README.md`. H = ((w − 4.68)+/15)² · e^{0.224 r̃}, γ = 0.43, θ refitted (`final_params` in `final_results.json`, old values in `final_params_v2`). The daily `daily_S_storm_2004_2024.npz` and `daily_H_hazard_2004_2024.npz` have been rebuilt, and the v2 files are kept as `*_v2_superseded`. External metrics: StormEvents 0.981, UF/IFAS 0.704, NASS citrus 0.634, RMA storm month 0.397, exposure tiers 0.99 / 1.23 / 0.82 / 1.04.

## 2026-12-09 daily table switched to per-day wind

User rule (2026-12-08): the hurricane index H and the tier are given per day. Only the expected loss and the claim probability use the largest daily value in the 30 days up to that day. The old daily table wrote the county p90 wind of the whole storm onto three days, "the nearest day and one day either side", so when read per day a high value stayed for one day after the storm left.

The current daily tables (`daily_S_storm_2004_2024.npz`, `daily_H_hazard_2004_2024.npz`):

- Wind: the best-track wind field, taking each cell's maximum sustained wind for the UTC day, then the county p90. Storms whose wind field has a Florida maximum below 10 m/s on that day are not counted. When two storms hit the same county on the same day the larger value is taken. County-days with a wind field above zero use it, and the other county-days use the ERA5 daily maximum gust ÷ 1.3. New key `storm_day` (the county-day has a best-track wind field).
- Rain: the rain of the same day, `r_t` is the same as in the old table.
- Parameters: `final_params` in `final_results.json`, not refitted (the loss model is fitted on the county × group × month panel and does not read the daily table). The claim probability layer `claim_layer_v21` is refitted on the new table (the original values are stored as `claim_layer_v21_3day_table`).
- Old table backups: `daily_S_storm_2004_2024_3day_superseded.npz`, `daily_H_hazard_2004_2024_3day_superseded.npz` (local, not committed. The committed old version is in git history).
- For the same county-day and the same wind value, H differs from the old table by less than one thousandth. The old table used unrounded fitted values and the new table uses the rounded values in `final_params` (4.73, 0.221), which matches the live online computation.

Basis and all comparisons (five versions: the old table, per-day wind with same-day rain, with the maximum rain during passage, with the previous day's rain, and so on, plus controls): `BF_perday_wind_table_check/rerun_comparison.md`. Switch script `BF_perday_wind_table_check/adopt_perday_table.py`, in-place rerun `BF_perday_wind_table_check/rerun_in_place.sh` (all 22 scripts exit=0, results identical file by file with the mirror rerun). Do not run `AM_hazard_H/build_v21_products.py` again (it would rewrite the daily table under the old rule). For the calibration table use `AM_hazard_H/rebuild_H_calibration_table.py`.
