# AO. Freeze line: hazard F → crop layer → claim probability (2026-10-10)

`policy.json` is frozen first. The workflow corresponds one to one with the hurricane line.

## Data
- ERA5 hourly 2 m temperature, icechunk snapshot (the same snapshot as the gust reference), Florida 0.25° box, 2004–2025 (`extract_era5_t2m.py`, 1 s per year). Night window 12Z d to 11Z d+1, assigned to d. Per grid cell: Tmin, freezing degree-hours below 0 °C and −2 °C, hours ≤0, and the maximum temperature of the previous 24 h.
- County aggregation (`build_county_nightly.py`, `era5_county_weights.npz`): the **coldest grid cell** (cold-air pooling, which a 28 km field smooths away) is primary and the area mean is secondary.
- Labels: RMA cause codes Freeze / Frost / Cold Wet Weather / Cold Winter, deductible inversion and censoring as in C/U (`build_freeze_labels.py`). Freeze payments in 2004–2025 are $204 million, 97% in November–March. Citrus $117 million, vegetables $83 million. 455 positive county × group × month cells.
- ERA5 credibility: ranks of known major freeze nights among the 7,600 nights in the citrus belt: 2010-01-11 1st, 01-10 2nd, 2010-12-28 3rd, 2018-01-18 7th, 2010-01-09 9th, two 2022 nights in the top 40.

## Choice of hazard F (`select_F.py`, `select_F_by_group.py`, `select_F_anomaly.py`)

The problem with absolute-temperature forms (depth below 0 °C, freezing degree-hours, × duration): StormEvents detection is 0.87, but the claim probability is **not monotonic** in F, and the RMA total ratio is 0.3–0.76. The cause is geographic mixing: the ERA5 freeze nights are mostly over fallow winter fields in the north, while the claims are in the citrus and vegetable areas of the center and south. Within citrus, binning by coldest-night temperature is cleanly monotonic: >2 °C claim 1%, 0–2 °C 6%, −2–0 °C 22%, −4–−2 °C 63%, <−4 °C 82%.

**The county-relative form is adopted**: F = max(T_design − Tmin, 0), T_design = the 5th percentile of the coldest-grid-cell Tmin of this county's 2004–2024 winter nights (`county_design_temperature.csv`). Physical meaning: crops are planted within their climatic tolerance, and the damage depends on how much colder a night is than the local design temperature (the engineering analogy is the design wind speed).

| Form | StormEvents freeze AUC | Citrus Spearman / total ratio | Vegetables | Other fruit | Citrus claim rate by F quintile |
|---|---|---|---|---|---|
| Absolute depth below 0 °C | 0.870 | 0.39 / 0.87 | −0.12 / 0.52 | 0.15 / 0.84 | 0.14→0.71 |
| County p02 anomaly depth | 0.935 | 0.48 / 1.00 | 0.19 / 0.89 | 0.02 / 0.80 | 0.10→0.84 |
| **County p05 anomaly depth (adopted)** | **0.981** | 0.44 / 1.23 | **0.29 / 1.02** | **0.18 / 0.86** | 0.03→0.60 |
| p05 × hours ≤0 | 0.934 | 0.56 / 0.84 | 0.03 / 0.42 | 0.22 / 0.74 | — |

## Crop layer and interaction terms (`fit_freeze_layer.py` → `fit_freeze_layer.json`)
S_g = 1 − exp(−θ_g φ_g^γ F), winter rows (November–March), leave-one-year-out: exposure-row Spearman 0.36, total ratio 1.15. Citrus 0.44 / 1.23, vegetables 0.29 / 1.02. γ = 1.45, θ citrus 0.018, vegetables 0.044, other fruit 0.035 per °C of exceedance.

| Pre-registered interaction term | Coefficient | Permutation p | Verdict |
|---|---|---|---|
| F × previous-day maximum temperature (expected: freeze is heavier after warmth, +) | **−0.28** | 0.00 | Exceeds the permutation null but the **sign is opposite to the expectation** (cold day = heavier advective freeze). Not adopted, recorded |
| F × same-day gust | −0.24 | 0.03 | Marginal, no improvement in leave-one-year-out. Not adopted |
| F × hours ≤0 | +0.28 | 0.14 | None |

Claim probability layer P_g = 1 − (1 − b_g)e^{−k_g S*_g} (S*_g = θ_g φ_g^γ F_z², the notation of paper eq:claim): k citrus 4.1, vegetables 2.2, other fruit 2.4. Leave-one-year-out Brier 0.059 (climatology 0.074), and the octile calibration follows the diagonal. Threshold table `F_calibration_table.csv`: F=0 claim 2.7%. 0–1 °C 4.4%. 1–2 7.5%. 2–3 12%. 3–5 19%. **>5 °C 61% (>$100,000 36%)**.

## External checks
- StormEvents freeze county-day detection AUC **0.981** (the hurricane S is deliberately 0.28–0.49 here).
- NASS county citrus yield change relative to the previous season (non-hurricane seasons, 326 county-seasons): pooled −0.09, none. By season 2008 +0.41, 2009 +0.42, **2010 +0.57**, 2022 +0.28, but 2011 (the freeze of 12/2010) −0.40. Yield change is dominated by the HLB trend and harvest timing, and the freeze yield signal at the county × season scale is weak and unstable. The citrus freeze evidence comes mainly from RMA and StormEvents.
- The UF/IFAS 2010 freeze report is not yet parsed (to do).

## Products
`daily_freeze_2004_2025.npz` (67 counties × day × 8 groups: F, Tmin, S_g). For the linking step see the freeze section of the AN README.

## Independent county-level freeze loss reports: what was found (2026-10-11)

| Source | Granularity | Result |
|---|---|---|
| StormEvents Frost/Freeze crop amounts (on disk) | Forecast zone → county, 42 records with amounts and 12 events since 2004 | Pooled Spearman(F, $) 0.43, but within the 2010-01 event −0.43 and 2010-12 +0.43. NWS spreads the amounts evenly over zones, so there is no between-county resolution and it cannot serve as a judge |
| FSA NAP non-insured crop payments (on disk) | County × program year 2013+ | Unrelated to winter F (−0.25). NAP covers all causes |
| USDA 2010-01 disaster designation | 60/67 counties | Nearly statewide, no discriminating power |
| UF/IFAS EIAP disaster report pages | — | County reports exist only for the hurricanes Michael, Irma, Ian…. **No freeze reports for 2010-01, 2010-12, 2022** |
| Roka/Ozores-Hampton/McAvoy 2010-01 southwest Florida | 5-county total | Of 52,600 acres of vegetables, 16,670 acres lost, pre-harvest loss >$147 million. The FSHS paper returned 403 and was not retrieved |
| FDACS 2010-12 | State | $273 million (through 12-20), later $370 million including indirect losses |
| **FDACS 2026-02-20 "Winter Storms Ezra and Gianna"** | **State × crop**, list of 66 counties | Total $3.17 billion. Loss rates and areas by crop are complete. No county level. The UF/IFAS 2026 freeze survey is in progress and the county figures are "to be released later" (`FDACS_2026_Freeze_Report.pdf` saved) |

Result: **there is no public county-level freeze loss report for 2004–2024**. The finest available are the 2010 southwest Florida 5-county total and the 2026 state × crop figures. The only independent county-level label has to wait for the UF/IFAS 2026 freeze assessment, which will be a true out-of-sample test (the model is fitted on 2004–2024, ERA5 is extracted through 2026-03-30, and `winter_2026_county_F_peak.csv` is ready: 36 counties in the severe tier and 31 in the possible tier).

## Two out-of-sample magnitude comparisons that can already be made (`external_report_comparison.json`)

| Event | Model (conditional production loss, S/κ × field value) | Report | Ratio |
|---|---|---|---|
| 2010-01 southwest Florida, 5-county vegetables | $82M (S/κ 0.13–0.14) | Roka et al. >$147M (32% area loss, McAvoy about 70% of crop) | 0.56 |
| 2026 winter, statewide vegetables | $243M (S/κ 0.13) | FDACS $718M (33–100% by crop) | 0.34 |
| 2026 winter, statewide strawberries and blueberries (other_fruit) | $149M (0.125) | FDACS $386M (80–90%) | 0.39 |
| 2026 winter, statewide citrus fruit | $16M (0.07) | FDACS fruit $85M (tree $327M and future yield $221M counted separately) | 0.19 |
| 2026 winter, statewide sugarcane | $9M (0.012) | FDACS current season $576M (35%) | **0.015** |

Reading: the model's loss rate is learned from the "deductible-inverted d" of RMA insured crops. For a freeze that occurs once in several decades, its conditional loss rate of 13% is 2.5 to 3 times lower than the reported 33–100%. The saturating form 1−exp(−θ·F) reaches only 15% for citrus at F=9, which shows that θ is pushed down by the relatively mild freezes of 2004–2024, and extrapolation to an extreme event like 2026 will systematically underestimate. The near-zero sugarcane value is a label defect: RMA sugarcane freeze claims are extremely rare (θ≈0.003), but sugarcane freeze losses are real and need another label. In the citrus report 80% is tree and future yield, while this model counts only current-season fruit.

These comparisons are "reported estimates" and not measurements, and the 2026 figures are preliminary, but the direction is consistent: **the freeze line is low on extreme events and is not valid for sugarcane**. Both points belong in the paper and in the interface documentation.

## Event-level magnitude check and adoption of the convex response (`event_level_magnitude_check.csv`, `fit_convex_F.py` → `fit_convex_F.json`, 2026-10-11)

"No county-level report found" does not mean the data are useless: the 12 StormEvents freeze events with amounts + FDACS 2010-12 and 2026 + UF 2010 southwest combine into 15 **event-level total loss** points, which can test the model's ranking and tail across events.

| Metric | Linear F (v1) | **F² (adopted)** | Report |
|---|---|---|---|
| 15-event Spearman | 0.73 | 0.73 | — |
| Dynamic range max/min | 4× | 11× | 22,000× |
| Median model/report, events ≥$100 million | 0.72 | **0.95** | — |
| Median model/report, events <$100 million | 16.5 | 22 | — |
| RMA leave-one-year-out citrus / vegetables / total ratio | 0.44 / 0.29 / 1.15 | 0.47 / 0.30 / 1.00 | — |

With ρ free the data give ρ=2.0 (consistent with the squared-law form of the hurricane line). The logistic-gate variant gives no extra gain. S_g = 1 − exp(−θ_g φ^γ F²) is adopted, and the daily product, the claim layer (Brier in the json) and the interface are updated. The old linear parameters are kept as `params_v1_linear`.

**Still unresolved**: overestimation of small events. Half of the cause is in the labels (StormEvents small events fill in only some forecast zones, so the amounts are low) and half in the model (any statewide cold night accumulates $1–3 hundred million over 67 counties × field value). For the 2026 extreme event with F² the model gives $550M against the reported $1,765M (the $576M sugarcane is not in the model, and without it the ratio is 0.46). Magnitude credibility of this line: the event ranking is reliable, large-event magnitude reaches 0.5–1.0, and small events are not credible.

## v3 candidates: multi-night accumulation and within-county exposure share (`policy_v3.json`, `test_v3_candidates.py` → `test_v3_candidates.json`, 2026-10-11)

| Candidate | Exposure-row Spearman | Citrus | Vegetables | Other fruit | Total ratio |
|---|---|---|---|---|---|
| Current: monthly maximum F² | 0.369 | 0.484 / 1.08 | 0.298 / 0.84 | 0.200 / 0.61 | 0.99 |
| Multi-night accumulation Σ F² | **0.394** | **0.511** / 0.98 | **0.313** / 0.80 | 0.190 / 0.49 | 0.90 |
| Farmland-weighted grid exceedance max | 0.338 | 0.472 | 0.268 | 0.248 | 0.91 |
| Farmland-weighted Σ | 0.362 | 0.490 | 0.278 | 0.243 | 0.84 |
| F² × within-county exposure share | 0.369 | 0.485 | 0.296 | 0.200 | 0.98 |
| Grid-level design temperature, coldest grid cell | 0.345 | 0.470 | 0.290 | 0.238 | 1.01 |

Multi-night accumulation has the right direction (citrus +0.027, vegetables +0.015), but the exposure-row improvement of +0.025 does not reach the preset 0.03 and other fruit drops slightly, so it is **not adopted under the rule** and is recorded as "the most promising change for the next version". The within-county exposure share is worse throughout: the ERA5 28 km grid has only 4–8 cells in a county, so the "exposure share" has no resolution.

Judgment: the single-factor model is already close to the upper limit that county-level ERA5 can give (the Spearman correlations among the various monthly F aggregations are 0.9–1.0). The remaining variance is below the county scale: cold pockets, orchard frost protection, crop varieties. The next lever is to **change the temperature source** and not to add factors: PRISM daily minimum temperature 800 m/4 km (observation interpolation, since 1981) or HRRR 2 m temperature 3 km (since 2014), followed by farmland-weighted exposure. This is the same kind of change as "HURDAT replacing the ERA5 wind" in the hurricane line.

## v4: second dimension, freeze type and duration (`policy_v4.json`, `extract_era5_type.py`, `test_v4_type.py` → `test_v4_type.json`, 2026-10-11)

Pre-registration correction: v1 took "warm previous day → heavier" as the expectation, which is the dormancy-release logic of temperate deciduous fruit trees. The devastating Florida citrus freezes (1962, 1983, 1985, 1989, 2010-01) were all **advective**, characterized by cold days, wind, and many hours of duration. v4 pre-registers the signs accordingly: degree-hours +, previous-day maximum temperature −, dew-point deficit − (dry cold radiation freezes can be protected by sprinkler irrigation), gust +. A new ERA5 t2m+d2m extraction gives the grid-level "degree-hours below the grid design temperature", the dew-point deficit at the coldest moment, and the previous-day maximum temperature.

| Modifier (multiplied onto F²) | Coefficient | Permutation p | Sign | Leave-one-year-out exposure-row Spearman (baseline 0.368) | Citrus (0.484) |
|---|---|---|---|---|---|
| Degree-hours DH (depth × duration) | **+0.24** | **0.00** | ✓ | 0.369 | 0.490 |
| Within-event Σ DH | +0.22 | 0.00 | ✓ | 0.365 | 0.480 |
| Previous-day maximum temperature | −0.11 | 0.11 | ✓ | 0.370 | 0.494 |
| Dew-point deficit | −0.13 | 0.18 | ✓ | 0.366 | 0.489 |
| Gust | −0.19 | 0.05 | ✗ | 0.371 | 0.500 |

Reading: **duration is a real modifier** (it exceeds the permutation null and has the right sign), but it gives no gain in leave-one-year-out ranking. In Florida "a deeply cold night is a long cold night", F and DH correlate at 0.82 on exposed nights, and depth already carries the duration. The signs of the three air-mass-type variables are all consistent with the advective hypothesis, but none exceeds the permutation null. The gust has a reversed sign (calm radiation nights lose more, which contradicts the fact that sprinkler frost protection is more effective in calm wind, unexplained).

Decision: by the rule DH reaches "adoptable", but it gives zero predictive gain and the real-time path needs hourly temperature, so it is **recorded as "validated modifier, not deployed"**. The formula stays F². The value of this section is physical: the second dimension of freeze exists in the data, but it is collinear with the first dimension.

## v5: freeze type and five crop/ground-state modifiers (`policy_v5.json`, `extract_era5_v5.py`, `test_v5.py` → `test_v5.json`, 2026-10-11)

| Modifier (multiplied onto F²) | Pre-registered sign | Coefficient | Permutation p | Sign | Leave-one-year-out exposure rows (baseline 0.368) / citrus (0.484) | Verdict |
|---|---|---|---|---|---|---|
| **Cloud cover TCC** (night mean at the coldest grid cell) | − | **−0.445** | **0.00** | ✓ | **0.372 / 0.503** | **Adopted** |
| 10 m wind that night (night mean) | + | −0.32 | 0.00 | ✗ | 0.373 / 0.508 | Not adopted (reversed sign, second time) |
| Air-temperature anomaly over the previous 14 days | + | −0.13 | 0.00 | ✗ | 0.371 | Not adopted (reversed sign) |
| Chill accumulation over the previous 30 days | − | +0.10 | 0.49 | ✗ | 0.365 | None |
| Soil water swvl1 anomaly | − | +0.05 | 0.38 | ✗ | 0.368 | None |
| Same, radiation-type nights only (clear, calm, 29%) | − | +0.22 | 0.03 | ✗ | — | Reversed sign, not adopted |
| Rain-driven water-table proxy | − | −0.07 | 0.37 | ✓ | 0.367 | None |

**Cloud cover adopted**: clear nights lose more, and each standard deviation of cloud cover reduction multiplies the loss by 1.56. Physics: on clear nights radiative cooling is strong and the near-surface inversion is deep, so the orchard and crop-layer temperatures are much lower than the ERA5 2 m air temperature, and cloud cover is a quantity that ERA5 measures well. The v5 formula is S_g = 1 − exp(−θ_g φ^γ F² e^{c·z_TCC}), c = −0.45 (`fit_freeze_layer.json`, old parameters kept as `params_v2_F2`). The claim layer is refitted, the daily product contains `tcc` and `tcc_mult`, and the interface returns `cloud_cover_peak_night` and `clear_sky_multiplier`.

**The three reversed-sign findings together tell one consistent story**: calm wind (−), clear nights (−) and a warm previous two weeks (−) all point to **radiation-type** freezes dominating the 2004–2024 RMA losses, and not to the advective type I pre-registered in v4. A 1989-style advective major event occurs only once in these 21 years (2010-01), and in the sample it cannot outweigh dozens of radiation nights. The pre-registered wind signs were wrong both times. This is an example of data correcting a physical prior, and the paper should state it as it is. Soil moisture has a positive sign on radiation nights (wetter soil is worse), contrary to the intuition of irrigation frost protection. It is unexplained and not adopted.

After this round the freeze line has two factors: temperature depth F and cloud cover. The second dimension, "freeze type", enters the model through cloud cover, with the reversed wind sign as supporting evidence.

## Temperature source diagnostic: ERA5 against FAWN observations (`fawn/`, 2026-10-11)

FAWN (Florida Automated Weather Network, 47 stations, since 1998, built for frost protection) daily summaries for 2004–2026 are fully downloaded (`fawn/*_daily*`, the station table `fawn_stations.csv` comes from the official FAWN location table). 2 m daily minimum temperature against the ERA5 night-time coldest value, 91,561 station-nights in winter:

| Basis | All winter nights bias / RMSE | FAWN ≤2 °C, 9,271 nights, bias / RMSE / rank correlation | Share of the 2,077 FAWN ≤−2 °C nights on which ERA5 is also ≤−2 |
|---|---|---|---|
| ERA5 nearest grid cell | +0.7 / 3.3 | **+1.9 / 3.5 / 0.60** | 53% |
| ERA5 county coldest grid cell | −0.3 / 3.1 | +0.9 / 2.8 / 0.65 | 67% |

ERA5 is systematically warm on cold nights, and half of the observed nights below −2 °C are not below −2 °C in ERA5. Stations with the largest bias: Belle Glade +6.7, Carrabelle +6.2, Okeechobee +5.7, Wellington +5.2, Clewiston +5.2, Lecanto +5.1 °C. Four of the first five are in the EAA organic soil area (sugarcane, winter vegetables), where radiative cooling is extremely strong and the 28 km grid smooths it away completely. This is one source of the model giving zero for sugarcane and underestimating vegetables in 2026.

PRISM 4 km daily minimum temperature (`prism_tmin/`, 4,215 winter days, clipped to Florida, `download_prism.py`) against the same FAWN station-nights:

| Basis | FAWN ≤2 °C nights bias / RMSE / rank correlation | Share of ≤−2 °C observed nights captured | EAA four-station cold-night bias | Between-station ranking on major freeze nights (2010-01-11 / 2010-12-15 / 2022-01-30 / 2022-12-25) |
|---|---|---|---|---|
| ERA5 nearest grid cell | +1.9 / 3.5 / 0.60 | 53% | +5.8 | 0.70 / 0.56 / 0.69 / 0.95 |
| **PRISM grid cell** | **+0.5 / 2.5 / 0.75** | **78%** | **+1.2** | **0.97 / 0.86 / 0.95 / 0.96** |

PRISM is clearly better on every item, especially on the EAA and the between-station ranking of major freeze nights. Decision: the input of the temperature depth F is switched to PRISM (county coldest grid cell or farmland-weighted, chosen in the next section), cloud cover still uses ERA5, and degree-hours stay with ERA5 (not deployed). County-level PRISM features: `build_prism_county.py` → `county_nightly_freeze_prism_2003_2026.csv.gz` (median 131 4 km grid cells per county, against 4–8 for ERA5), `county_design_temperature_prism.csv`.

**Independence note**: The PRISM input station table (`.stn.csv`) shows that it uses 240 stations in Florida, 35 of which are FAWN stations (34 of the 47 FAWN stations have a PRISM input station within 2 km). So "PRISM bias against FAWN +0.5" is not an independent validation, because PRISM is interpolated through these stations, and its error away from stations will be larger than this. This does not change the decision to switch source. What we want is the surface field closest to the observations. But the merit of PRISM has to be decided by downstream independent checks: StormEvents freeze detection (unrelated to FAWN) and RMA leave-one-year-out.

## v6: form selection and modifier retest after switching to PRISM (`fit_prism_line.py` → `fit_prism_line.json`, `build_prism_product.py`, 2026-10-11)

PRISM has 131 grid cells per county, so within-county exposure becomes possible. Pre-registered rule: choose the F form by StormEvents freeze detection, unless RMA citrus drops by >0.02. Modifiers follow the v4 rule.

| F form (PRISM) | StormEvents AUC | RMA leave-one-year-out citrus / vegetables / other fruit / sugarcane |
|---|---|---|
| ERA5 coldest grid cell (v5 reference) | 0.981 | 0.484 / 0.299 / 0.201 / — |
| PRISM coldest grid cell | 0.986 | 0.487 / 0.295 / 0.214 / 0.07 |
| PRISM coldest grid cell within farmland | 0.988 | 0.480 / 0.301 / 0.218 / 0.07 |
| **PRISM farmland-weighted mean exceedance (adopted)** | **0.991** | 0.471 / **0.329** / **0.261** / 0.08 |
| PRISM coldest × farmland exposure share | 0.990 | 0.465 / 0.331 / 0.252 / 0.08 |

Modifiers retested on PRISM F: cloud cover −0.24 (p=0, sign right, kept). Night wind −0.27 (p=0, still reversed). Warm previous two weeks −0.11 (p=0.13). Soil water −0.02 (p=0.93). The items rejected earlier were **not rejected because of a poor temperature source**, and the conclusions are unchanged after the switch.

Honest assessment of the gain: the switch raises the crop-independent detection from 0.981 to 0.991, improves the ranking for vegetables and berries by 0.03–0.06 each, leaves citrus flat, and sugarcane is still ≈0.07 (missing label). 4 km still cannot resolve orchard-scale cold pockets and frost protection, and the upper limit of the county-level ranking lies mainly there. The v6 parameters and the claim layer are written to `fit_freeze_layer.json` (the old ERA5 version is kept as `*_v5_era5`), the threshold table is `F_calibration_table_v6_prism.csv`, and the daily product is rebuilt.

## Pure-meteorology freeze hazard Fz (2026-10-11, the user pointed out that cloud cover belongs in the meteorology layer)

Aligned with the hurricane line: H = wind pressure × rain amplification is a pure meteorology layer, and phenology and crop sit in the S layer. The freeze is likewise defined as **Fz = F² · e^{c·z_TCC}** (cold exceedance × clear-sky amplification). Thresholds and the map use **Fz_C = √Fz = F·e^{c z/2}** (°C-equivalent): thresholds 1.3 / 4.8 / 6.2 °C-equivalent, claim rates 11–18% / 44% / 78% (`Fz_calibration_table_v6.csv`). Phenology does **not enter** the meteorology layer: it is a crop state, and once it enters, the layer can no longer be validated with crop-independent labels.

At the county-month level cloud cover gives no gain in threshold discrimination (claim AUC F 0.817 vs Fz 0.816, StormEvents 0.991 vs 0.991). Its role is in the crop layer (permutation p=0, citrus +0.02). It is put in the meteorology layer for structural consistency and interpretive consistency and not for threshold accuracy. The interface `hazard.index` and `tier.index` are labeled Fz_C, and `cold_exceedance_raw_C` keeps the unadjusted F.

## Event-level check of the pure-meteorology layer (crop-independent, 2026-10-11)
The earlier 0.76 on 15 events used Σ S_g/κ × field value, which mixed in the crop layer and the value table. A quantity with the meteorology layer only is used instead: Σ_county Fz peak × number of farmland grid cells (FSAID 1 km).

| Quantity | Spearman with the 15 event report totals |
|---|---|
| **Fz × farmland area, summed (pure meteorology)** | **0.76** |
| F × farmland area (no cloud cover) | 0.74 |
| Fz statewide mean | 0.73 |
| Number of counties with Fz ≥ severe threshold | 0.72 |
| Fz statewide maximum | 0.63 |
| Full chain S × value (control) | 0.76 |

The pure-meteorology layer alone reaches the event ranking of the full chain. The crop layer contributes nothing to the event ranking, and its role is in allocation across crops and in magnitude. The three largest events (2026, 2010-12, 2010-01) rank in the top three under the pure-meteorology quantity.

## Independent county-level freeze reports: channels (2026-10-11)
Public web pages confirm that there are no 2004–2024 county-level reports. The feasible channels by priority:
1. **FSA Loss Assessment Reports (LAR)**: the USDA designation letter of 2010-01-29 states explicitly that it reviewed the county LARs submitted by the FSA Florida State Office and determined that 60 counties reached the 30% single-crop loss threshold (`USDA_designation_letter_2010-01-29.pdf`). A LAR is filled in by each county emergency board as loss percentage and area by crop, and is a county-level record independent of insurance. It can be requested by FOIA from the FSA Florida State Office: five designations, 2010-01, 2010-12, 2022-01, 2022-12, 2026-01.
2. **UF/IFAS EIAP 2026 freeze assessment county table**: in progress, ask directly about the release time, and ask whether an internal county-level summary exists for 2010.
3. Florida Citrus Mutual / FDOC 2010 freeze fruit-drop and tree-damage district surveys. District-level freeze estimates in the NASS citrus forecast (production-region granularity).
4. County extension office annual reports and county-level loss estimates in local newspapers (county-by-county archive search).

## Public sources added (2026-10-11)
- **Roka, Ozores-Hampton & McAvoy 2010, Proc. FSHS 123** (`Roka_2010_FSHS_SWFL_freeze_losses.pdf`, public PDF retrieved): "Estimating Financial Losses to Vegetable Producers and Farmworkers from a Freeze Event", 2010-01-11…13 in five southwest Florida counties (Collier, Hendry, Lee, Charlotte, Glades). Table 2 gives loss rates **by crop** (revised): tomato 15% lost + 15% damaged, bell pepper 20/20, beans 30/0, sweet corn 30/0, squash 25/5, watermelon 10/20, potato 0/100. Area-weighted "lost" is about 17% and "lost + damaged" about 31%. Early estimate 30–40%. Table 3: grower loss $139.7M, total $196M. **No county-level split**, but this is the only crop-level independent loss rate for 2010.
- Model v6 five-county vegetables in the same window: S insurance scale 0.31–0.35, production scale 0.19–0.21 (F peak 6.8–7.2 °C-equivalent). Against the reported area-weighted "lost" 17% it is 1.1–1.2 times, against "lost + damaged" 34% it is 0.6 times, so it falls between the two. The five-county vegetable conditional production loss of $125M against the grower loss of $139.7M is 0.90. This is the first crop-level magnitude comparison on the freeze line that is independent of insurance, and both direction and magnitude match.
- NASS Florida citrus forecast archive (district freeze fruit-drop estimates): the connection from this machine to nass.usda.gov returns 000 (network unreachable), so it could not be retrieved. The FDACS and UF/IFAS pages are reachable.

## Design-based causal test (added later, 2026-10-12, `AP_drought_heat/did_freeze_drought.py` → `did_freeze_drought.json`)
It was not done before because of a process omission and not because the design does not apply. First test the concern that "a freeze hits the whole state at once, so state × month fixed effects absorb the treatment": with Fz_C ≥ 4.8 as treatment, 19 of the 20 treated winter months have both treated and control counties, and 52% of the treatment variance is within month (between counties). The design is usable.
County × crop group + month two-way fixed effects, clustered by year (21): ATT on d_f **+0.046 [0.009, 0.083]**. Event study: the two pre-periods +0.001 and +0.003 (contain zero), the current month +0.046, the two following periods ≈0. Exposure tiers (reference: no freeze) 1.3–3 °C +0.008, 3–4.8 +0.024, 4.8–6.2 +0.061, 6.2–9 +0.087, monotonic. The model-implied ATT +0.053 [0.034, 0.072] falls within the design interval. The same body of evidence as the hurricane line.

## Design-based test: two-way fixed-effects exposure-response and event study (`did_freeze.py` → `did_freeze.json`, 2026-10-12)

This was not done before and no reason was given, which is an omission. The user's concern is half right: a freeze often occurs statewide at the same time, so a **binary** "frozen vs not frozen" DiD has no control under month fixed effects. But F is a continuous, county-relative quantity, and counties still differ within the same month. Measured: 20% of the variance of Fz is within month (80% is statewide month-to-month difference, absorbed by the month fixed effects), and identification rests on this 20%. Florida winter panel, county × crop group + month fixed effects, clustered by year (21 clusters).

| Exposure tier Fz_C (°C-equivalent) | All crops | Vegetables | Citrus | Other fruit |
|---|---|---|---|---|
| 0–1.3 | −0.001 [−0.004, 0.002] | +0.002 | +0.001 | −0.013 |
| 1.3–4.8 | +0.011 [0.003, 0.020] | +0.031 [0.002, 0.060] | +0.005 | +0.034 |
| 4.8–6.2 | +0.053 [0.019, 0.088] | +0.091 [0.045, 0.137] | +0.012 | +0.048 |
| ≥6.2 | +0.078 [0.005, 0.150] | **+0.153 [0.076, 0.230]** | +0.017 [−0.034, 0.068] | +0.093 |

ATT (Fz_C ≥ 4.8) +0.046 [0.009, 0.083]. Event-study coefficients for the three months before the event −0.008 / +0.001 / +0.003, with all confidence intervals containing zero. The effect is only +0.046 in the current month and there is no lag in the following months (parallel trends pass). The **model-implied ATT** +0.053 [0.034, 0.072] falls within the design confidence interval [0.009, 0.083], the same kind of conclusion as the "formula and design agree" of hurricane line AB.

Limitations: identification uses only the 20% within-month variance, so the confidence interval is wider than for the hurricane line. All citrus tiers are positive but contain zero, because citrus freeze payments are often booked in later months (the freeze of 2022-12 is booked in 2023-01) and there are few citrus counties, so the event window is not fully aligned by loss month. The vegetable effect is clear and monotonic. The total magnitude of statewide events (like 2026) is not identifiable by design and can only be assessed by event-level total comparison.

## Addendum (2026-11-05): design test η for the fourth question

The "factor × treatment" design test for the freeze factors was run later in `AP_drought_heat/did_factor_eta.py` (the same script as the drought-heat line). The results and their interpretation are in the last section of `AP_drought_heat/README.md`. Cloud cover η = −0.027 [−0.067, +0.014], permutation p = 0.03 (p95 0.024). The sign is right, it exceeds the permutation null, and the interval contains zero.
