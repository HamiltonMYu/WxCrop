# AQ. Initial vulnerability of annual crops (what a crop is worth on the first day after planting): public data retrieval (2026-10-18)

## Problem
The two existing implementations (the map's `web/crop.js` v = f + (1−f)·p, and the loss model's `pilot_v5` φ = t/days to maturity with floor 0.02) both give ≈0 for annual crops on the planting day. All sources listed in the local `CALENDAR_SOURCES.md` contain only planting, maturity and harvest timing, with no cost or value, so they cannot give an initial value. Perennials already have the fix_floor of `crop_value_age.csv` (citrus 0.67, blueberry 0.20, sugarcane 0.25).

## Two types of public sources retrieved

### A. RMA staged guarantees (Dollar Plan stage guarantees): "what a planted crop is worth" on the insurance scale
This is the insurer's own definition: a crop just transplanted is guaranteed at only a fraction of the full amount, raised with growth stage. **Percentages and days are completely unchanged over 2007–2024** (tomato: 11 annual fact sheets + 2013 provisions. Pepper: 1999 provisions = 2024 provisions). Only the reference maximum guarantee (USD) changes by year, which does not affect the ratios. Files are in `raw_rma/` (37 files), the table is in `initial_value_stage_schedules.csv`.

| Crop | From transplanting | Second stage | Third stage | Full amount |
|---|---|---|---|---|
| Tomato (transplant) | **50%** days 0–29 | 75% days 30–59 | 90% days 60–74 | 100% from day 75 or start of harvest |
| Pepper (transplant) | **65%** days 0–44 | 85% days 45–79 | — | 100% from day 80 or start of harvest |
| Sweet corn | **65%** planting to tasseling | — | — | 100% tasseling to harvest |
| Strawberry | **100%** no stages (Dollar pilot through 2020, yield-based PRH from 2021) | | | |
| Cabbage | APH policy, no stages. Coverage attaches from transplanting (CP 10-0072, 23-0072 Wayback copies) | | | |
| Snap bean | Provisions 25-0105 (Wayback copy) have no stage table. Available in Florida only from 2025, not in the 2004–2024 panel | | | |
| Cotton, peanut, corn, soybean, potato | APH policy without stages. Coverage attaches in full from the planting date | | | |

### B. Enterprise budgets (UF/IFAS, UGA, Auburn): sunk cost on the production scale
Files are in `raw_budgets/` (30 files), the table is in `initial_value_budgets.csv`. Share of total cost or gross revenue already invested on the transplanting day ("establishment bundle" = seedlings/seed + fumigation + plastic mulch + drip irrigation + 60% of base fertilizer + 40% of land preparation machinery and labor):

| Crop | Year | Establishment bundle $ | Share of total cost | Share of gross revenue | Source |
|---|---|---|---|---|---|
| Tomato | 2017-18 / 2019-20 | 3,319 | 0.20 / 0.19 | 0.16 | SWFREC workbook + FE1087 |
| Pepper | 2019-20 | 5,592 | 0.30 | 0.27 | SWFREC + FE1088 |
| Strawberry | 2001-02 / 2008-09 / 2010-11 / 2012-13 | 3,400–4,700 | 0.15–0.17 | 0.14 | FE436 / FE1013 |
| Watermelon (cucurbits) | 2020 | 1,640 | 0.30 | 0.25 | SVAEC workbook |
| Cabbage | 2024-25 | 1,120 | 0.15 | 0.13 | SVAEC report |
| Sweet corn | 2016 | ~500 | 0.13 | — | HS-862 (only the total is given, the split is an estimate) |
| Peanut | 2018 / 2022 / 2025 | 240 / 265 / 293 | 0.23 / 0.24 / 0.24 | 0.23–0.26 | UGA 2018, 2022. UF 2025 |
| Cotton | 2018 / 2022 | 200 / 210 | 0.23 / 0.20 | 0.20 | UGA, with Auburn 2018 as a comparison |
| Field corn | 2018 / 2026 | 190 / 250 | 0.19 / 0.20 | 0.23 / 0.23 | FACETS 2018. UF SVAEC 2026 |
| Potato | 2008 (FE794, Smith & Taylor Hastings budget) | 1,230 | 0.30 | 0.27 | Seed potatoes 525 + fumigation/nematicide 340 + base fertilizer 275 + planting operations ~90. HS1446 (2022) states that seed potatoes are 13% of total cost |

### The two types of sources corroborate each other
Tomato RMA stage 1 = 50% × guarantee ($9,600 × 0.65 = $6,240) = **$3,120**, and the budget gives a planting-day sunk cost of **$3,319**. Pepper 65% × ($8,000 × 0.65) = $3,380, budget $5,592 (pepper seedling density is high). The magnitudes agree: **the RMA stage ratio is the initial φ on the insurance scale**, and the budget ratio is the initial φ on the production scale. The difference between the two is exactly the scale difference that κ handles.

## Answer to the "multi-year calendar" question
There is only one calendar (`crop_calendar.json`). What changes by year is the FSAID parcel layer (2018=FSAID7, 2022=FSAID11, 2024=FSAID13). Initial values change little by year. The insurance-scale RMA ratios are unchanged over 2007–2024. The production-scale budget ratios for the same crop differ by within ±3 percentage points between years (tomato 0.20→0.19, peanut 0.23→0.24, cotton 0.23→0.20). So each FSAID year can be linked to the budget of the matching year (2018: tomato 17/18, peanut/cotton UGA 2018, strawberry 12/13 nearest. 2022: tomato 19/20, peanut/cotton UGA 2022. 2024: UF 2025/2026), but the conclusion does not change with the year.

## Suggested φ replacement (acceptance run pending)
φ_g(t) = φ0 + (1 − φ0)·min(t/T, 1). φ0 takes the insurance-scale initial ratio (tomato 0.50, pepper 0.65, sweet corn 0.65, the vegetable group about 0.55 weighted by insured amount. Strawberry 1.0. Field crops have no RMA stages, so use the budget's 0.20–0.25). φ stays at 1 after maturity until the end of harvest. γ is expected to move from 0.46 toward 1. Acceptance basis: leave-one-year-out does not decrease, the vegetable county-months in the 8–9 planting period (where Irma 2017-09 was overestimated) improve, and the permutation null holds (shuffling the crop assignment of φ0).

## Second round of retrieval (2026-10-18)
- The main rma.usda.gov site keeps returning connection failure (000) from this machine, so the Wayback Machine was used (prefix `web.archive.org/web/2025id_/`) and three provisions were retrieved: cabbage 23-0072, snap bean 25-0105, tomato 24-0086. The tomato stages from 2024 are the same as in 2007.
- Cabbage is an APH policy without stages. The snap bean provisions have no stage table and Florida only starts in 2025. Both are treated as "full coverage from transplanting" and the initial value uses the budget.
- Potato: the Smith & Taylor Hastings 2008 budget in FE794 has item-by-item costs, and the planting-day sunk cost is 0.30 of total cost.
- FACETS 2018 corn parsing is complete (0.19). The FACETS peanut file on figshare keeps returning 500, so UGA 2018 peanut is used instead.

## Still not retrieved
None. Every crop group has at least one source. The sweet corn budget split is an estimate (the publication gives only the total), and there is no Florida budget for snap bean.

## Refit trial (2026-10-18, `policy_refit.json`, `refit_phi0.py` → `refit_phi0_results.json`. **Trial only, no model file or product was changed**)

Only the crop-layer θ_g and γ are refitted (H, a, w0, ρ, κ unchanged), leave-one-year-out 2004–2024, Florida county × crop group × month panel.

| Metric | v5 current (floor 0.02) | A insurance-scale φ0 | B production-scale φ0 |
|---|---|---|---|
| Storm-month Spearman | 0.405 | 0.399 | 0.405 |
| Total ratio | 1.016 | 1.027 | 1.021 |
| γ | 0.43 | 2.46 | **0.87** |
| Vegetables Spearman / ratio | 0.201 / 0.86 | 0.195 / 0.90 | 0.198 / 0.89 |
| Cotton | 0.468 / 1.04 | 0.422 / 1.03 | 0.480 / 1.04 |
| Peanut | 0.476 / 0.85 | 0.473 / 0.87 | 0.470 / 0.84 |
| Grain and oilseed | 0.388 / 0.77 | 0.354 / 0.86 | 0.392 / 0.76 |
| Vegetables, storm August–September, total ratio (162 rows) | 0.74 | 0.76 | 0.76 |
| Vegetables 2017-09 total ratio | 2.26 | 2.16 | 2.17 |
| Field crops, storm May–July, total ratio (249 rows) | 0.82 | 1.02 | 0.75 |
| φ on September 1 (vegetables / cotton / peanut) | 0.08 / 0.85 / 1.0 | 0.67 / 1.0 / 1.0 | 0.29 / 0.89 / 1.0 |
| Permutation (B's φ0 shuffled across crops 60 times) | — | — | Observed 0.405 = null median 0.405, p=0.60 |

Reading:
- **Predictive power is the same in all three versions.** B neither drops nor rises, and the permutation shows that "which crop gets how much initial value" has no detectable effect on the leave-one-year-out ranking. A drops on cotton and grain.
- **Structurally B is right**: γ goes from 0.43 back up to 0.87. Half of the γ<1 in the current model compensates for the 0.02 floor. With a sourced φ0, γ approaches 1 and the phenology term returns to its original meaning of "share of value". A sets φ of APH crops to 1 all year, which removes the phenology of field crops, and the model compensates with γ=2.46, which is not acceptable.
- For planting-period vegetables the direction of the problem is opposite to what was first thought: vegetables in storm August–September are **underestimated** (0.74), not overestimated, and φ0 pushes it to 0.76, which is far from enough. The 2.2-fold overestimate of vegetables in 2017-09 is a county distribution problem and not phenology.
- Result: **the current model stays unchanged**. If B is adopted later for interpretability (φ0 = budget sunk-cost share, γ≈0.87), performance is unchanged and the formula is easier to explain. A is not adopted.

## Refit trial v2: adding a growing-season gate, covering the hurricane crop layer, the hurricane claim layer, the UF/IFAS external check and the freeze crop layer (2026-10-19, `refit_phi0_v2.py` → `refit_phi0_v2_results.json`. Still only a trial)

The error of the v1 trial: φ0 also took effect outside the growing season (progress 0 → φ = φ0), which adds value out of nothing to winter cotton and peanut. v2 changes this to φ = max(progress, φ0·1[crop in the field]), and keeps 0.02 outside the growing season.

| Metric | v5 current | A insurance scale | B production scale |
|---|---|---|---|
| Hurricane storm-month Spearman / total ratio | 0.405 / 1.016 | 0.399 / 1.019 | 0.405 / 1.017 |
| Hurricane γ | 0.43 | 0.62 | 0.46 |
| Hurricane vegetables / cotton / peanut / grain Spearman | 0.201 / 0.468 / 0.476 / 0.388 | 0.189 / 0.421 / 0.473 / 0.387 | 0.200 / 0.471 / 0.474 / 0.389 |
| Hurricane vegetables August–September total ratio | 0.74 | 0.75 | 0.75 |
| Hurricane field crops May–July total ratio | 0.82 | 1.02 | 0.80 |
| **Hurricane claim layer Brier (H≥1)** | 0.1820 | 0.1835 | 0.1818 |
| **UF/IFAS cross-event concordance** | 0.703 | 0.704 | 0.703 |
| Freeze exposure-row Spearman / total ratio | 0.335 / 0.986 | 0.316 / 0.979 | 0.334 / 0.985 |
| Freeze vegetables / cotton | 0.331 / 0.209 | 0.328 / 0.142 | 0.330 / 0.210 |
| Freeze γ | 2.58 | 1.02 | 2.66 |
| φ on September 1 vegetables | 0.08 | 0.43 | 0.17 |

Reading: with the gate, B is almost identical to the current model item by item (difference ≤0.003), and γ only goes from 0.43 to 0.46 (the 0.87 of v1 was an artifact of raising the non-growing season). A drops on hurricane cotton (−0.047) and freeze cotton (−0.067). The claim probability, UF/IFAS and freeze results show no change in any of the three places. **The result is unchanged: the current model stays. Neither version of φ0 has a detectable benefit, and A is harmful.**

### Drought-heat line (`refit_phi0_drought.py` → `refit_phi0_drought_results.json`)
Seasonal exposure = φ-weighted mean SPEI-120 deficit, and φ0 changes the exposure directly. 2,027 county × crop group × crop-year rows, leave-one-year-out:

| Metric | v5 current | A insurance scale | B production scale |
|---|---|---|---|
| Exposure-row Spearman / total ratio | 0.545 / 1.014 | 0.524 / 1.016 | 0.544 / 1.014 |
| Peanut / cotton / grain | 0.335 / 0.297 / 0.249 | 0.228 / 0.165 / 0.198 | 0.323 / 0.275 / 0.250 |

A loses the most on drought (peanut −0.11, cotton −0.13). Setting φ to 1 during the growing season of field crops cancels the weighting of "in which growth stage the deficit occurs", and drought improved from 0.52 to 0.545 precisely thanks to this weighting. B drops slightly by 0.001–0.02.

### Summary of coverage
There are five places affected by φ: the hurricane S crop layer, the hurricane claim layer P, the freeze S crop layer, the drought-heat seasonal exposure and crop layer, and p^η of the monthly settlement model U1/H1. The first four were tested for all three versions. **U1/H1 was not tested** (it uses the monthly φ table in p^η, η≈0.3, which has the same origin as the S layer and is expected to be equally insensitive, but it was not run). Of the external labels only UF/IFAS was rerun (unchanged). NASS citrus is not affected (citrus φ is constant 1).

## Additive form B+ (rerun added 2026-10-19)

The user pointed out: if d is defined as the realized value share, the planting day should already equal s, and max(d, s) reduces to the additive form φ = s + (1−s)·d (the same form as the map's perennial v = f + (1−f)·p). The scripts `refit_phi0_v2.py` / `refit_phi0_drought.py` gain the variant `B+` (environment variables `VARIANTS=B+ OUT_SUFFIX=_additive`), and the results are in `*_results_additive.json`. This is still an experiment and the model is unchanged.

| Location | v5 current | B max | B+ additive |
|---|---|---|---|
| Hurricane crop layer storm Spearman | 0.405 | 0.405 | 0.403 |
| Hurricane γ | 0.43 | 0.46 | 0.58 |
| Claim layer Brier | 0.1820 | 0.1818 | 0.1823 |
| UF/IFAS concordance | 0.703 | 0.703 | 0.703 |
| Freeze exposure-row Spearman / cotton | 0.335 / 0.209 | 0.334 / 0.210 | 0.331 / 0.204 |
| Freeze γ | 2.58 | 2.66 | 2.16 |
| Drought-heat exposure-row Spearman | 0.545 | 0.544 | 0.538 |
| Drought-heat peanut / cotton / grain and oilseed | 0.335 / 0.297 / 0.249 | 0.323 / 0.275 / 0.250 | 0.298 / 0.254 / 0.237 |

Result: B+ is slightly lower throughout than B max and the current model (hurricane −0.002, freeze −0.004, drought-heat −0.007, peanut −0.037, cotton −0.043). The additive form raises φ for the whole season (September 1 vegetable φ 0.08→0.23, cotton 0.85→0.89), which smooths out the growth-stage weighting further, and the fit compensates with a larger γ (hurricane 0.43→0.58), but it cannot make up the loss. All three forms are within noise, with the ranking v5 ≈ B max > B+ > A. The current model is kept.

## Decision (2026-10-19)

If an annual-crop initial value is introduced, adopt the **B max form**: φ = max(d, s·1[in field]), s = budget establishment cost share (tomato .20, pepper .30, sweet corn .13, peanut .24, cotton .22 ...). Reasons: it fixes only the starting point in the first weeks after planting and leaves the rest of the curve unchanged. The additive form s+(1−s)d flattens the growth-stage gap and lowers freeze and drought-heat for peanut and cotton by about 0.04 each. A (RMA stages) removes the growth-stage weighting of APH crops and is harmful. Perennials keep the map's current v = f + (1−f)·p (f is the tree asset, which sits alongside the fruit value, so additive is reasonable). B max is equivalent to the current model in accuracy. **Written into the three WxCrop loss lines and the map on 2026-10-19**. See `../AU_phi0_adoption/README.md` for implementation and refit results. This directory stays as the trial record.
