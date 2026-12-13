# AP. Drought-heat line: hazard D → crop layer → claim probability → linking step (2026-10-11)

`policy.json` was frozen first (candidate forms, windows, interaction terms and signs, selection rule). It has the same structure as hurricane (H) and freeze (Fz).

## Data ("the good database")
- **gridMET** 4 km daily values 1979–present: precipitation P, grass reference evapotranspiration PET, daily maximum temperature, VPD, radiation. The Florida subset was extracted through THREDDS/OPeNDAP for 2003–2026 (`extract_gridmet.py`, 25 s per year) and farmland-weighted to county with FSAID (`build_county_daily.py`, 581,761 county-days). It was chosen over AORC/ERA5 because P and PET are on the same grid, which is the standard input of SPEI.
- **USDM** US Drought Monitor, county weekly table 2000–2026 (`download_usdm.py`, 93,599 county-weeks), crop-independent labels: D2+ area ≥50%, DSCI.
- **RMA** cause codes Drought + Heat + Hot Wind (`build_labels.py`): 2004–2024 $188 million (Drought 129, Heat 83), peanut 86, cotton 51, citrus 26. 1,793 positive county × group × months, mostly May–September.
- **FSAID IrrigStatus** irrigated share by county × crop group (citrus, vegetables, sugarcane 100%, field crops 37%). **SSURGO** 0–100 cm available water capacity county mean (6.9–23.8 cm).

## Choice of hazard D (`select_D.py`, crop-independent)
| Form | USDM D2+ detection AUC | Spearman with DSCI |
|---|---|---|
| SPEI-30 / 60 / 90 | 0.708 / 0.807 / 0.847 | 0.40 / 0.58 / 0.65 |
| **SPEI-120 (adopted)** | **0.876** | **0.658** |
| SPEI-180 / 270 | 0.889 / 0.848 | 0.62 / 0.54 |
| SPI-90 (precipitation only) | 0.826 | 0.62 |
| deficit × heat / × VPD multiplier (90 d) | 0.80 / 0.81 | 0.52 |
| heat only (30–90 d) | 0.62–0.64 | 0.18–0.21 |

D = max(SPEI-120, 0), where SPEI is the 120-day (P − PET) standardized by county × calendar month and then negated. Heat as a multiplier does not improve detection, and the precipitation-evapotranspiration balance is better than precipitation alone.

## Crop layer: monthly vs seasonal (`fit_D_layer.py`, `fit_D_season.py`)
Monthly (loss month) panel leave-one-year-out: exposed rows 0.35, peanut 0.20, cotton 0.24, citrus negative. The reason: drought payments are booked in the harvest month and not in the month in which the deficit occurs. Changed to a **seasonal panel** (county × crop group × crop year, April–September), with D taken as the **phenology-weighted seasonal mean** (the "deficit × growing season" interaction term):

| Seasonal D definition | Exposed-row Spearman | Peanut | Cotton | Grain and oilseed | Total ratio |
|---|---|---|---|---|---|
| Seasonal maximum | 0.49 | 0.14 | −0.01 | 0.06 | 1.01 |
| Seasonal mean | 0.52 | 0.22 | 0.14 | 0.20 | 1.02 |
| **Phenology-weighted mean (adopted)** | **0.545** | **0.34** | **0.30** | **0.25** | 1.01 |

S_g = 1 − exp(−θ_g · D̄_φ^ρ), ρ = 0.60 (`fit_D_season_spei120.json`). Citrus θ≈0 (irrigated, few drought claims), and likewise vegetables and sugarcane. The drought-heat line is effective for field crops (peanut, cotton, corn and soybean). Window sensitivity: with 60/90 d the seasonal exposed rows are 0.564/0.551, within 0.02, and by the rule the 120 chosen by USDM is kept.

## Pre-registered interaction terms
| Interaction term | Expected | Monthly (spei120) | Seasonal (spei120) | Verdict |
|---|---|---|---|---|
| deficit × phenology | crop layer | — | maximum→phenology-weighted +0.055 | **Adopted (i.e. D̄_φ)** |
| deficit × heat (degree-days >32 °C) | + | +0.10, p 0.03, leave-one-year-out +0.004 | −0.003, p 0.93 | Weak monthly, none seasonal, not adopted |
| deficit × VPD | + | +0.06, p 0.10 | 0.00 | Not adopted |
| deficit × preceding 90 d precipitation | − | spei60 −0.35 p 0.00; spei120 +0.10 p 0.49 | — | Window-dependent, not adopted |
| deficit × irrigated share | − | −0.15, p 0.53 | −0.08, p 0.49; leave-one-year-out 0.545→0.557, peanut 0.34→0.36 | Sign right and leave-one-year-out rises, but the static permutation fails (few county × group units), not adopted, recorded as the most promising |
| deficit × water capacity AWC | − | +0.10 (opposite sign) | — | Not adopted |

## Claim layer and thresholds (`build_product.py`)
Seasonal claim probability P_g = 1 − (1 − b_g)e^{−k_g S*_g} (S*_g is the θ_g φ_g^γ term of the seasonal D_z, notation of eq:claim in the paper): leave-one-year-out Brier 0.144 vs climatology 0.226, sextile calibration close to the diagonal. Thresholds are preset by the SPEI convention at D = 0.5 / 1.0 / 1.5 (moderate/severe/extreme). USDM comparison: share of county-weeks with D2+ area ≥50% is 1% (D<0.25) → 12% (0.5–1) → 27% (1–1.5) → 46% (1.5–2) → 62% (>2).

## External tests
- USDM (crop-independent): weekly detection 0.876. Seasonal D̄_φ against the season mean of DSCI 0.594.
- NASS Florida field-crop county yield (381 county crop-years): S against d_prod 0.08. Corn 0.36, peanut 0.08, cotton −0.03. **On the same rows the RMA label itself against d_prod is only 0.13**, so the Florida field-crop yield label is weak (irrigation, small area), which is not a model problem. A five-state panel would need gridMET extended, not done.
- 2026 spring drought (USDM statewide D2+ 97% in March–May): an out-of-sample event. The product covers up to 2026-10-09 and can be tested against 2026 crop-year RMA/reports.

## Products and linking step
`daily_drought_2004_2026.npz` (67 counties × day × 8 groups: D, season-to-date S). `assess_drought_risk` / `load_drought_index_day`, the `hazard=drought` endpoint and chat tool, and a map button. Limits: the crop layer is credible only for field crops. D is a seasonal cumulative quantity, and the S of "the day" is the season-to-date value. There is no forecast beyond the real-time path.

## v2–v3: flash drought and heat term (`test_flash.py`, `structure_test.py`, `finalize_v3.py`, `gate_v3.py`, 2026-10-11)

**Motivation**: 2023 was the year with the largest drought-heat payments since 2004 ($45M, $19M in August), yet the SPEI-120 of Jackson in August 2023 was 0. It was a flash drought plus heat in July–September (August precipitation 81 mm against PET 177 mm, 30-day degree-days z +1.06), and the 120-day window was flattened by the wet spring.

| Structure (seasonal panel, leave-one-year-out) | Exposed-row Spearman | Peanut | Cotton | Grain | ρ | 2023 total ratio |
|---|---|---|---|---|---|---|
| v1: D̄_φ(120 d)^ρ | 0.545 | 0.34 | 0.30 | 0.25 | 0.60 | 0.38 |
| A: D̄_φ^ρ · e^{c₁ zF30 + c₂ zH30} | 0.541 | 0.50 | 0.43 | 0.35 | **0.07 (degenerate)** | 0.46 |
| B: F30^ρ · e^{c₂ zH30} | 0.571 | 0.47 | 0.43 | 0.35 | 0.42 | 0.51 |
| **C (adopted): (D̄_φ + c·F30)^ρ · e^{c₂ zH30}** | **0.577** | **0.50** | **0.46** | **0.36** | 0.45 | 0.45 |
| D: F30^ρ | 0.558 | 0.43 | 0.38 | 0.33 | 0.70 | 0.46 |

F30 = the seasonal maximum of the phenology-weighted SPEI-30 deficit over June–September (flash drought), H30 = the maximum of the phenology-weighted 30-day >32 °C degree-day z over the same period. In structure A ρ degenerates to 0.07 (the base exposure flattens and everything rests on the modifying terms), so by the preset rule "ρ in a reasonable range" C is used instead: **slow deficit + flash-drought deficit added as the exposure, with heat as a multiplier**. Permutation: flash-drought share c = 0.75 (null 95th percentile 0.17, p = 0), heat c₂ = 0.116 (95th percentile 0.065, p = 0). The two are correlated at 0.62 and are each still significant jointly. Claim-layer Brier 0.137 vs 0.227.

**Pure-meteorology threshold Dz**: same structure as the crop layer with phenology removed: Dz = (SPEI120⁺ + 0.75·SPEI30⁺)·e^{0.116 z_heat30}. Weekly detection of USDM 0.840 (SPEI-120 alone 0.876), DSCI 0.63, RMA growing-season monthly claim AUC 0.60 (SPEI-120 0.57). By tier: Dz<0.5 claim 11%, USDM D2+ 1.5%. 0.5–1 17% / 6%. 1–2 21% / 14–24%. 2–3 22% / 38%. >3 34% / 62%. Thresholds 0.5 / 1.0 / 2.0. With Dz, Jackson 2023-08-20 changes from "baseline" to judgeable, which is the direct gain of v3.

**Disagreement between the 2026 spring drought and USDM**: USDM statewide D2+ 96% in March–May, while the gridMET SPEI-120 statewide mean is only 0.75–0.95 (the mean of historical months with D2+≥50% is 1.12). USDM combines hydrology, long records and ground reports, and the recent months of gridMET are provisional data. D was **low** against USDM in spring 2026, and the threshold would give "mild/likely" where USDM gives "severe". Recorded as a known disagreement, to be judged after RMA 2026 settlement on which side is closer to the loss.

## Interaction-term summary (drought-heat line)
Adopted: deficit × phenology (seasonal weighting), slow deficit + flash drought (exposure added), deficit × heat (multiplier). Not adopted: × VPD (collinear with heat, not significant jointly), × preceding 90 d rain (window-dependent), × irrigated share (sign right, leave-one-year-out up 0.01–0.02, static permutation fails), × soil water capacity (opposite sign).

## Seasonal threshold (`gate_season.py`, `gate_season_v2.py`, 2026-10-11, user suggestion)
The monthly threshold discriminates weakly (claim 11% → 34%) because drought is a cumulative process and payments are booked in the harvest period. Changed to the **season-to-date** pure-meteorology quantity Dz_season = (mean of the SPEI-120 deficit to date over April–September + 0.75 × maximum of the SPEI-30 deficit to date over June–September) × e^{0.116 z_heat}, on 425 county × crop years with field-crop insurance:

| Metric | Monthly Dz | **Seasonal Dz_season** | Seasonal slow deficit only |
|---|---|---|---|
| RMA field crop any-claim AUC | 0.60 | 0.64 | 0.585 |
| RMA >$100k claim AUC | 0.63 | **0.71** | 0.61 |
| USDM season (≥1/4 weeks D2+) AUC | — | 0.77 | **0.87** |
| USDM DSCI season-mean Spearman | 0.63 (weekly) | 0.54 | **0.78** |

The two referees do not want the same quantity: USDM follows the slow deficit (0.87), and insurance loss follows "slow + flash drought + heat" (0.71). Thresholds are set by loss (the insured county-season percentiles of Dz_season p50/p75/p90 = 1.27 / 1.68 / 2.69):

| Tier | County-seasons | Claim | >$100k | Mean loss cost | USDM severe-drought seasons |
|---|---|---|---|---|---|
| Baseline <1.27 | 213 | 66% | 24% | 0.2% | 1–11% |
| Mild 1.27–1.68 | 106 | 81% | 49% | 0.5% | 13% |
| Likely 1.68–2.69 | 63 | 84% | 65% | 0.8% | 22% |
| Severe >2.69 | 43 | 91% | 74% | 0.9% | 65% |

"Any claim" is already 66% at baseline: field crops have small drought claims almost every year, so the effective metrics of the threshold are the >$100k claim rate (24% → 74%) and the mean loss cost (4.5 times). The endpoint and the map now classify tiers by Dz_season, and return both the seasonal slow deficit (comparable with USDM) and the value of the day. Reliability assessment updated: the seasonal large-claim AUC of 0.71 is in the same band as the event level of freeze and the county-month level of hurricane, and the monthly level is not credible.

## Why reliability is not higher: diagnosis and v4 (2026-10-11)

**Measure the ceiling first**. For two field crops in the same county and year the Spearman between RMA drought d is 0.52–0.66. **For the same crop in adjacent counties in the same year it is 0.71** (1,149 pairs). No county-level meteorological model can exceed the agreement between adjacent counties, so 0.71 is the approximate ceiling of this label, and the 0.577 of v3 is already 80% of it. In addition, deductible inversion crowds the d of positive payments into 0.30–0.52 (quartiles), the label is close to binary, and rank correlation is naturally suppressed. The year × crop mean explains only 30% of the variance of d, and most of it is within-county difference.

**What is missing is not meteorological variables** (`test_bucket_stage.py`): replacing SPEI with a soil water balance from SSURGO water capacity gives leave-one-year-out 0.580. Adding the deficit in the flowering and pod-setting window gives 0.575–0.584. Both are within noise.

**Is irrigation what is missing? Test again with the right data, and is the answer no**. The static FSAID irrigated-share permutation fails. The RMA Summary of Business by Type/Practice/Unit (`sobtpu/`, all of 2004–2025 downloaded, Florida 136,720 rows) gives irrigated and non-irrigated insured amounts by county × crop × year: the median non-irrigated share is 0.97 for cotton, 0.82 for peanut, 0.54 for corn, 1.0 for soybean. Tested as a multiplier e^{c₃ z} (`test_practice_modifier.py`) it gave +0.28 the first time, permutation p=0, leave-one-year-out 0.625, **but the multistart fit (`multistart_v4.py`, 24 random starts) showed that this was a local solution of the optimizer**: the global optimum coefficient is −0.08 (sign opposite to expectation), every leave-one-year-out fold is negative, and leave-one-year-out is 0.589. By the sign rule it is **not adopted, and v3 is restored**. Lesson: the objective function of a multiplicative saturating model has several local solutions, every fit needs multiple starts, and the single-start results of the earlier lines should be rechecked (whether the key parameters of hurricane and freeze are stable across starts, to do).

A side finding: in county-years where both practices are insured, the all-cause loss cost of non-irrigated units is lower than that of irrigated ones (0.004 vs 0.007, 74 county-years). Irrigated units are more expensive and claim more actively, so the physical expectation "non-irrigated → more vulnerable" is overridden by institutional factors in the insurance data, which may be why the sign is negative.

**Current state**: v3 structure, leave-one-year-out 0.577 against the ceiling 0.71, about 80%. The remaining gap: label binarization, within-county parcel differences, cause-code attribution, the institutional effect of irrigation.

**Multistart recheck (`multistart_audit_H_Fz.py`)**: the crop layers of hurricane v2.1 and freeze v6 each with 16 random starts converge to a single optimum (hurricane γ 0.43, a 0.224, w0 4.68. Freeze γ 2.59, c_TCC −0.242, consistent with the reported values). Start dependence appears only in the irrigation multiplier of the drought-heat line, and the parameters of the two earlier lines are unaffected.

## Design-based causal test (added later, 2026-10-12; `did_freeze_drought.py`)
It was not done earlier because of an omission in the process. The concern "drought hits the whole state at the same time and the time fixed effect absorbs the treatment" is tested with data: with the seasonal Dz_season ≥ 1.68 as treatment and year as time, 12 of the 15 seasons with treatment have both treated and control counties, and 35% of the treatment variance is within season (between counties). That is lower than freeze (52%) and hurricane, but not zero, so the design is usable with lower power.
County × crop group + year fixed effects, field crops 1,125 county × group × seasons, clustered by year (21): ATT on d **+0.028 [−0.009, +0.066]** (the interval contains zero). Exposure tiers (reference Dz_season below p25): p25–p50 +0.008, p50–p75 +0.051, p75–p90 +0.064, >p90 **+0.112**, monotone. Drought has no "event day", so the event study does not apply. Reading: direction and monotonicity hold, and the average effect is not significant because the treatment varies little within season and there are only 21 clusters. This agrees with the overall reliability of the drought-heat line. Model-implied ATT (`did_drought_model_att.py`, the same 1,125 rows): **+0.054 [0.036, 0.072]**, design ATT +0.028 [−0.009, +0.066]. The model effect falls inside the design interval but toward its upper edge, and the model may overestimate the loss of treated seasons by about a factor of two. This does not contradict the seasonal total ratio of 1.05 (the total ratio is dominated by untreated seasons).

## Addendum (2026-11-05): design test η for the fourth question (`did_factor_eta.py` → `did_factor_eta.json`)

Before this only the hurricane line had run the "factor × treatment" design test (AB `run_interaction_wind_control.py`), and the factors of freeze and drought-heat had only been permutation-tested as multipliers of the crop layer. To unify the methodology of the three lines, this step was run after the fact, with the same formula as hurricane: d = α_cg + λ_t + βT + γz_m + θT·z_m + δz_x + ηT·z_x + ε, insured-amount weighted, clustered by year, 200 permutations for the null of η (weather factors shuffled within county, static factors shuffled between counties).

**Drought-heat** (seasonal panel 1,125 rows, T = Dz_season ≥ 1.68, z_m = slow deficit):

| Factor | Expected | η [CI] | Permutation p95 | p | Verdict |
|---|---|---|---|---|---|
| Heat z_heat (adopted as multiplier) | + | **+0.032 [−0.008, +0.072]** | 0.018 | **0.00** | Sign right and beyond the permutation, but the interval contains zero |
| Flash drought flash (adopted as additive term) | + | +0.007 [−0.033, +0.048] | 0.014 | 0.34 | No effect as an amplifier (in the index it is an additive term, δ = +0.021 [−0.006, 0.047]) |
| VPD | + | +0.009 [−0.012, +0.029] | 0.017 | 0.35 | None |
| Irrigated share z_irr (static, between-county permutation) | − | **−0.031 [−0.057, −0.006]** | 0.019 | **0.00** | All three pass: the drought effect is smaller in irrigated counties |

Reading: heat agrees with the crop-layer Result (direction right and beyond the permutation), but with 21 year clusters the interval contains zero, which has the same origin as check 1 of the drought-heat line not being significant. The irrigated share fails the static permutation at the crop layer (p 0.45–0.53, § "most promising" in the table above) and passes in the design: once the design absorbs the county baseline α_cg, η is identified only by "drought season × irrigated share". By design the index contains weather only, and irrigation belongs to the crop layer/parcel layer, so it is only recorded here and the index is not changed.

**Freeze** (winter panel 10,099 rows, T = Fz ≥ 4.8, z_m = cold depth F):

| Factor | Expected | η [CI] | Permutation p95 | p | Verdict |
|---|---|---|---|---|---|
| Cloud TCC (adopted, clear-sky amplification) | − | **−0.027 [−0.067, +0.014]** | 0.024 | **0.03** | Sign right and beyond the permutation, interval contains zero |
| Night wind W10N | − | +0.001 [−0.015, +0.016] | 0.019 | 0.93 | None |
| Previous 14 days warm WARM14 | + | +0.021 [+0.000, +0.041] | 0.034 | 0.35 | Interval just excludes zero, permutation fails |
| Soil water SOIL | − | −0.052 [−0.073, −0.030] | 0.054 | 0.07 | Sign right, interval excludes zero, permutation marginal |

Reading: cloud agrees with the crop layer (c = −0.243, p < 0.005), and in the design it is beyond the permutation but the interval contains zero. Only 20% of the freeze T variance is within month, and the wide interval of η has the same cause.
