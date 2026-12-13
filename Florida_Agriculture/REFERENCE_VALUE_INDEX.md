# Florida agriculture reference-value index

This index answers three maintenance questions:

1. Which file supplies the runtime dollar value?
2. Which files can be used as an observed or near-ground-truth validation reference?
3. Which authority supports each value, and is that source actually archived locally?

The index does not make unlike quantities interchangeable. Gross crop output, standing-plant replacement value, survey percentage loss, insurance indemnity, and observed production are separate measures.

## 1. Runtime economic-value files

| File | Role | Use in the Agent |
|---|---|---|
| [`crop_economic_value.csv`](crop_economic_value.csv) | Canonical numeric seasonal-output and plant/inventory dollars per acre | Direct runtime input to parcel Value-at-Risk |
| [`crop_economic_value_README.md`](crop_economic_value_README.md) | Accounting boundary, lookup order, and evidence-status definitions | Explains what is and is not included in dollars |
| [`crop_economic_value_coverage.md`](crop_economic_value_coverage.md) | Acreage-weighted grounded/provisional/proxy/missing audit | Prevents numerical coverage from being described as ground-truth coverage |
| [`crop_value_age.csv`](crop_value_age.csv) | Perennial young-to-mature value fraction and age profile | Places a parcel within the asset-value range when `v_fix` is available |
| [`crop_value_fix.json`](crop_value_fix.json) | Per-parcel age-collapsed standing-asset fraction | Parcel-specific perennial age/value adjustment |
| [`SOURCES.md`](SOURCES.md) | Detailed legacy derivations and source links | Human audit trail for value/age parameters; not read as a numeric runtime table |
| [`Agents/Crop_Value_Agent.py`](../Agents/Crop_Value_Agent.py) | Deterministic valuation service | Crop-first lookup, `cal_key` fallback, acreage scaling, and dollar-first result |

## 2. Loss and production references

These files can validate a model at different aggregation levels. None provides complete parcel-level ground truth.

| File | Reference quantity | Appropriate comparison | Important limitation |
|---|---|---|---|
| [`sources/Milton_Percentage_Loss.xlsx`](sources/Milton_Percentage_Loss.xlsx) | Milton survey/model percentage loss by county and commodity group | County/group rank and approximate biological-loss percentage | Respondent average with sparse affected acreage; not every FSAID parcel |
| [`weather_loss_analysis/milton_reference_coverage_report/plant_group_coverage.csv`](weather_loss_analysis/milton_reference_coverage_report/plant_group_coverage.csv) | Join coverage between the Milton Excel and FSAID plant groups | Whether a reported group can be applied to mapped parcels | Coverage is classification compatibility, not observation coverage |
| [`weather_loss_analysis/milton_actual_loss_validation/rma_milton_county_crop_claims.csv`](weather_loss_analysis/milton_actual_loss_validation/rma_milton_county_crop_claims.csv) | Paid USDA RMA indemnity and matched liability by county × insured crop | Absolute-dollar magnitude and county/crop relative ranking | Insured operations only; policy terms and deductibles affect payout |
| [`weather_loss_analysis/milton_actual_loss_validation/nass_citrus_production_comparison.csv`](weather_loss_analysis/milton_actual_loss_validation/nass_citrus_production_comparison.csv) | NASS citrus forecast-to-final and county production comparisons | State direction and published-county citrus rank checks | Forecast error and non-Milton causes remain possible |
| [`weather_loss_analysis/milton_actual_loss_validation/analysis_summary.json`](weather_loss_analysis/milton_actual_loss_validation/analysis_summary.json) | Event filters, totals, and exact source hashes | Reproducibility and source identity | Summary metadata, not a training label |
| [`weather_loss_analysis/milton_actual_loss_validation/README.md`](weather_loss_analysis/milton_actual_loss_validation/README.md) | Definitions and reproduction instructions | Correct interpretation of RMA and NASS results | RMA source ZIPs are intentionally outside Git |
| [`weather_loss_analysis/milton_citrus_agent_validation/county_predictions_scored.csv`](weather_loss_analysis/milton_citrus_agent_validation/county_predictions_scored.csv) | Blind county-level Agent predictions scored against the Milton Excel | Existing relative-ranking evaluation | Prediction and reference populations are not identical |
| [`weather_loss_analysis/milton_citrus_agent_validation/VALIDATION_SUMMARY.md`](weather_loss_analysis/milton_citrus_agent_validation/VALIDATION_SUMMARY.md) | Validation design, metrics, and limitations | Interpretation of the scored county results | Not an independent source dataset |
| [`weather_loss_analysis/milton_citrus_insurance_validation/county_comparison.csv`](weather_loss_analysis/milton_citrus_insurance_validation/county_comparison.csv) | New reviewed Agent full-county/aligned dollars versus RMA Citrus fruit/tree indemnity | Dollar magnitude, county ranking, seasonal-versus-tree diagnostic | Insurance payout is net of policy terms and is not biological ground truth |
| [`weather_loss_analysis/milton_citrus_insurance_validation/validation_metrics.json`](weather_loss_analysis/milton_citrus_insurance_validation/validation_metrics.json) | Aggregate totals, rank baselines, loss-rate correlations, QA and interval coverage | Determines whether apparent agreement comes from value scale or damage judgment | Ten-county descriptive validation |
| [`weather_loss_analysis/milton_citrus_insurance_validation/README.md`](weather_loss_analysis/milton_citrus_insurance_validation/README.md) | Interpretation of the new dollar comparison | Start here for findings and limitations | Validation report, not an independent source |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_rerun_v2/report.html`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_rerun_v2/report.html) | Fresh current-framework Milton Citrus Agent rerun versus RMA indemnity | Latest ten-county dollar, rank, severity, interval, and repeat-run stability assessment | Portable report; insurance remains a financial outcome rather than biological ground truth |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_rerun_v2/county_comparison.csv`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_rerun_v2/county_comparison.csv) | Fresh county-level biological fractions, Agent dollars, RMA liability/indemnity, errors, and interval coverage | Exact latest validation rows | Ten Citrus counties only; HIP-WI excluded |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_rerun_v2/trace_audit.csv`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_rerun_v2/trace_audit.csv) | Label-isolation and tool-use audit for the fresh run | Confirms no prediction-time web search or Milton survey prior | Trace QA, not a loss reference |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v3/report.html`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v3/report.html) | Current parcel-preserving Milton Citrus validation with permanent standing-asset semantics | Best current technical comparison of Agent dollars, component allocation, ranks, and residual error | Portable report; RMA indemnity is a financial reference rather than biological ground truth |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v3/parcel_predictions.csv`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v3/parcel_predictions.csv) | 4,993 mapped-back parcel predictions with crop state, hazards, damage, VaR, and central USD loss | Parcel-level audit and future spatial diagnostics | Damage inference is shared within 547 crop-hazard cohorts |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v3/county_comparison.csv`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v3/county_comparison.csv) | Current county aggregation after parcel-level monetary calculation | Exact seasonal/permanent-tree component comparison against RMA | Ten counties; HIP-WI excluded |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/report.html`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/report.html) | Fresh identical-input repeat of the current parcel validation | Current accuracy, component, interval, and Agent repeatability assessment | V3–v4 changes are sampling variation, not a new model treatment |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/repeatability_metrics.json`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/repeatability_metrics.json) | Paired 547-cohort and ten-county v3–v4 diagnostics | Numerical and rank stability of Agent damage estimates | Two runs characterize observed repeatability but not the full sampling distribution |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/county_repeatability.csv`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/county_repeatability.csv) | Exact county changes, errors, and interval membership for v3 and v4 | Locates which counties improved or regressed in the repeat | RMA remains an insurance reference, not biological ground truth |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/no_change_diagnosis.json`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/no_change_diagnosis.json) | Treatment-equivalence, paired tests, warning coverage, segment variation, and logging QA | Explains why v4 did not materially improve over v3 | V3/v4 are two identical-contract samples, not a treatment/control experiment |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/log_quality.json`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-12_parcel_v4/log_quality.json) | Prediction/trace/case-artifact completeness audit | Verifies that every expected cohort has a valid local trace and case record | Historical case records are backfilled; new runs save full workflow artifacts directly |
| [`weather_loss_analysis/milton_citrus_hazard_loss_diagnostic_2026-08-14/report.html`](weather_loss_analysis/milton_citrus_hazard_loss_diagnostic_2026-08-14/report.html) | Component-rate diagnostic of Milton wind, seven-day precipitation, flood depth/duration, Agent damage, and RMA Citrus outcomes | Determines whether remaining error comes from hazard-to-damage transfer after removing fruit/tree dollar values | Ten fruit counties and nine tree-quantity counties; insurance and sparse survey outcomes are not parcel biological ground truth |
| [`weather_loss_analysis/milton_citrus_hazard_loss_diagnostic_2026-08-14/county_hazard_loss_comparison.csv`](weather_loss_analysis/milton_citrus_hazard_loss_diagnostic_2026-08-14/county_hazard_loss_comparison.csv) | Acreage-weighted county hazard summaries, Agent fruit/tree fractions, RMA component rates, and rank gaps | Exact county-level reproduction of the low-rho diagnosis | County aggregation can hide grove-level nonlinearity |
| [`weather_loss_analysis/milton_citrus_hazard_loss_diagnostic_2026-08-14/data_quality.json`](weather_loss_analysis/milton_citrus_hazard_loss_diagnostic_2026-08-14/data_quality.json) | Hazard-bin resolution, joins, reference coverage, intercorrelations, and verified pipeline semantics | Identifies measurement problems before any curve recalibration | Diagnostic metadata, not a loss label |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-14_parcel_v5_hazard_treatment/report.html`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-14_parcel_v5_hazard_treatment/report.html) | Label-sealed v4-to-v5 technical comparison after wind semantics, parcel flood footprint, and component-pathway treatment | Current hazard-to-loss ranking diagnosis and recommended next source improvement | Ten fruit counties and nine determined-tree counties; modest directional improvement is not calibration |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-14_parcel_v5_hazard_treatment/hazard_treatment_correlations.csv`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-14_parcel_v5_hazard_treatment/hazard_treatment_correlations.csv) | Exact v4/v5 hazard-to-reference and hazard-to-Agent Spearman tests with fixed-seed county bootstrap intervals | Reproduces wind over-transfer, flood-fraction under-transfer, and remaining component coupling | Small n and multiple descriptive comparisons |
| [`weather_loss_analysis/milton_citrus_insurance_validation_2026-08-14_parcel_v5_hazard_treatment/analysis_validation.json`](weather_loss_analysis/milton_citrus_insurance_validation_2026-08-14_parcel_v5_hazard_treatment/analysis_validation.json) | Independent row, join, hash, rho, artifact, trace, and case-completeness QA | Confirms the report calculations and sealed inference-contract files | Overall assessment is share-with-caveats, not biological validation |
| [`weather_loss_analysis/milton_tree_insurance_value_bridge_2026-08-12/tree_insurance_value_bridge_metrics.json`](weather_loss_analysis/milton_tree_insurance_value_bridge_2026-08-12/tree_insurance_value_bridge_metrics.json) | RMA coverage-level reconstruction and one-half-value sensitivity for Milton citrus trees | Separates coverage-value scaling, paid indemnity, and a determined-quantity biological-loss proxy | The determined-quantity value is a sensitivity proxy; public summaries cannot reconstruct unit-level deductible adjustment exactly |
| [`weather_loss_analysis/milton_tree_insurance_value_bridge_2026-08-12/tree_insurance_value_bridge.csv`](weather_loss_analysis/milton_tree_insurance_value_bridge_2026-08-12/tree_insurance_value_bridge.csv) | Nine positive-liability counties on liability, full-reference, payout, and determined-loss bases | County-level diagnosis of tree-component level and spatial mismatch | RMA reference values and determined quantities remain insurance constructs |
| [`weather_loss_analysis/citrus_value_validation_2026-08-13/report.html`](weather_loss_analysis/citrus_value_validation_2026-08-13/report.html) | Single-basis output contract plus NASS/UF validation of current Citrus tree and fruit value construction | Decides whether unit values or parcel exposure quantities should change first | FSAID and NASS inventory definitions/years differ; fruit event-price comparison is a sensitivity, not a causal Milton label |
| [`weather_loss_analysis/citrus_value_validation_2026-08-13/county_exposure_audit.csv`](weather_loss_analysis/citrus_value_validation_2026-08-13/county_exposure_audit.csv) | Ten-county FSAID 2023 acres and implicit trees versus like-year NASS 2023 and stale-year NASS 2024 commercial acres and trees | Diagnosing inventory-year bias and county heterogeneity before future tree-count/productive-acre calibration | Does not identify which individual parcel acres are inactive or nonbearing; do not treat the 2024 comparison as a like-year Agent error |
| [`weather_loss_analysis/citrus_value_validation_2026-08-13/metrics.json`](weather_loss_analysis/citrus_value_validation_2026-08-13/metrics.json) | Exact output-contract, tree-exposure, fruit-rate, source-integrity, and decision metrics | Machine-readable basis for the 2026-08-13 value decision | No runtime dollar values were changed by this audit |
| [`weather_loss_analysis/VALIDATION_RUN_LOGGING.md`](weather_loss_analysis/VALIDATION_RUN_LOGGING.md) | Required per-run manifest, event, trace, case-artifact, failure, and hash logging contract | Operational instructions for all future parcel validation runs | Logs contain operational model/parcel data and must not contain credentials |
| [`weather_loss_analysis/milton_statewide_loss_2026-08-13_v1/README.md`](weather_loss_analysis/milton_statewide_loss_2026-08-13_v1/README.md) | Full Milton FSAID XII statewide screening run: 145,641 parcels, 1,477 reviewed cohorts, county/crop aggregation, parcel SQLite, and complete trace inventory | Current statewide map delivery and parcel-level biological/dollar lookup | Evidence-conditioned estimate; not observed ground truth or insurance indemnity; most forage valuation is proxy-based |
| [`weather_loss_analysis/milton_statewide_insurance_correlation_2026-08-13/report.html`](weather_loss_analysis/milton_statewide_insurance_correlation_2026-08-13/report.html) | Post-hoc full-state Agent map comparison with public RMA conventional indemnity | Directional county and county-by-crop rank validation, sensitivities, and uncertainty | Supports relative screening only; RMA is an insured financial outcome, not gross biological loss or parcel ground truth |
| [`weather_loss_analysis/milton_statewide_insurance_correlation_2026-08-13/correlation_metrics.csv`](weather_loss_analysis/milton_statewide_insurance_correlation_2026-08-13/correlation_metrics.csv) | Six prespecified Spearman cohorts with bootstrap intervals and p-values | Exact positive-correlation results and positive-indemnity sensitivity | The positive-only strict county result is weak and not statistically distinguishable from zero |
| [`weather_loss_analysis/milton_statewide_insurance_correlation_2026-08-13/loss_interval_rank_sensitivity.csv`](weather_loss_analysis/milton_statewide_insurance_correlation_2026-08-13/loss_interval_rank_sensitivity.csv) | Lower/central/upper Agent county estimates scored against the same RMA county ranks | Checks whether the positive direction depends on selecting the central error-bar value | These are three conditional Agent estimates, not statistical confidence draws |
| [`weather_loss_analysis/milton_statewide_insurance_correlation_2026-08-13/commodity_crosswalk.csv`](weather_loss_analysis/milton_statewide_insurance_correlation_2026-08-13/commodity_crosswalk.csv) | Reviewed RMA commodity-to-FSAID crop-group mapping and explicit exclusions | Auditable county-by-crop join policy | Broad or whole-farm products are excluded from strict matching |

## 3. Source files archived in this repository

| Local file | Authority/content | Value supported |
|---|---|---|
| [`sources/Prices.pdf`](sources/Prices.pdf) | USDA RMA AIB, 2026 Avocado Trees, Miami-Dade, Plan 40 | Stage I/II/III values of $64/$150/$187 per tree; also used only where a sibling-tree proxy is explicitly labeled |
| [`sources/ASB2024_VegetablesMelonsAndBerries.pdf`](sources/ASB2024_VegetablesMelonsAndBerries.pdf) | USDA/NASS Florida 2024 Annual Statistical Bulletin excerpt | Published Florida vegetable, berry, potato, and watermelon production values |
| [`sources/AH507_veg.pdf`](sources/AH507_veg.pdf) | USDA NASS usual planting and harvesting dates | Crop calendar support only; not an economic value source |
| [`sources/CV292.pdf`](sources/CV292.pdf) | UF/IFAS 2017–18 Vegetable Production Handbook | Agronomic/calendar context; older supporting source |
| [`sources/EP450.pdf`](sources/EP450.pdf) | UF/IFAS Central Florida gardening calendar | Regional calendar context only |
| [`sources/EP451.pdf`](sources/EP451.pdf) | UF/IFAS North Florida gardening calendar | Regional calendar context only |
| [`sources/EP452.pdf`](sources/EP452.pdf) | UF/IFAS South Florida gardening calendar | Regional calendar context only |
| [`sources/VH021.pdf`](sources/VH021.pdf) | UF/IFAS 2025 Florida Vegetable Gardening Guide | Current representative planting/harvest dates; not dollar values |
| [`sources/Milton_Percentage_Loss.xlsx`](sources/Milton_Percentage_Loss.xlsx) | Uploaded Milton loss reference workbook | Survey/model percentage-loss reference described above |

`sources/fsaid-12.gdb.zip` and `sources/cb_2025_12_place_500k.zip` are authoritative spatial inputs, not economic or loss-value references.

## 4. Local authoritative data stored outside this repository

The complete Quick Stats archive is intentionally kept in the adjacent data workspace because of size. The active Florida survey crop table used for 2024 dollars is:

```text
<download folder>/nass_quickstats_bulk_20260807/florida_survey/qs.crops_20260807_fl_survey.tsv
```

Useful audit and derived files in the same snapshot:

```text
<download folder>/nass_quickstats_bulk_20260807/completeness_audit.json
<download folder>/nass_quickstats_bulk_20260807/data_quality_report.json
<download folder>/nass_quickstats_bulk_20260807/derived/florida_survey_all.csv.gz
<download folder>/nass_quickstats_bulk_20260807/derived/crop_output_area_records.csv.gz
<download folder>/nass_quickstats_bulk_20260807/all_files.sha256
```

The raw all-state crop archive is `raw/qs.crops_20260807.txt.gz`. Use the snapshot audit/hash files before treating a derived extract as complete.

## 5. Official references located online but not archived locally

| Official source | Values or decision supported | Registry status |
|---|---|---|
| [USDA NASS 2024 Florida State Agriculture Overview](https://www.nass.usda.gov/Quick_Stats/Ag_Overview/stateOverview.php?state=Florida&year=2024) | Florida crop production dollars and harvested acres for major annual crops, sugarcane, hay, blueberry, and avocado | Grounded where commodity definitions match; basket/group rows are proxy |
| [USDA NASS Crop Values 2024 Summary](https://www.nass.usda.gov/Publications/Todays_Reports/reports/cpvl0225.pdf) | National small-grain, sorghum, and soybean fallback values | Proxy when Florida observations are unavailable |
| [USDA/FDACS Florida Citrus Statistics 2023–24](https://www.nass.usda.gov/Statistics_by_State/Florida/Publications/Citrus/Citrus_Statistics/2023-24/FCS2024.pdf) | $220.707 million all-citrus on-tree value and 249,800 bearing acres | Grounded seasonal citrus value |
| [USDA RMA Summary of Business](https://www.rma.usda.gov/tools-reports/summary-of-business) | Coverage-normalized 2024 nursery insured inventory and crop-insurance cross-checks | Provisional asset value because only insured business is observed |
| [USDA RMA Nursery Value Select](https://www.rma.usda.gov/about-crop-insurance/highlighted-initiatives-plans/nursery-value-select) | Confirms that nursery coverage is inventory/asset based | Structural accounting support |
| [UF/IFAS FE1002 — blueberry enterprise budget](https://ask.ifas.ufl.edu/publication/FE1002) | Young and mature establishment costs excluding separately identified infrastructure | Grounded plant-asset range |
| [UF/IFAS FE1115 — mango profitability](https://edis.ifas.ufl.edu/fe1115) | 80 trees/acre and $7,667/acre gross crop revenue | Grounded but older seasonal value |
| [UF/IFAS AE540 — papaya irrigation/economics](https://ask.ifas.ufl.edu/publication/AE540) | 29,000 lb/acre, 85% pack-out, and $0.40/lb; $9,860/acre derived seasonal value | Provisional; plant-asset value remains missing |
| [UF/IFAS HS303 — dragonfruit](https://edis.ifas.ufl.edu/publication/HS303) | Florida biology, bearing age, lifespan, and production context | Biology only; dollar value remains a labeled tropical-sibling proxy |
| [UF/IFAS HS309 — caimito](https://edis.ifas.ufl.edu/publication/HS309) | Explicit statement that production figures do not exist | Missing; automatic dollars prohibited |
| [UF/IFAS MG242 — Japanese persimmon](https://edis.ifas.ufl.edu/publication/MG242) | Florida acreage and cultivar context | Missing; no enterprise output/standing-tree pair found |

The URLs in this section are source locators, not proof that the corresponding PDF or webpage has been copied into `sources/`. If a source is later archived, record its local filename and checksum here and in the relevant manifest.

## 6. Fast lookup by question

| Question | Start here |
|---|---|
| What dollar value does the Agent currently use? | `crop_economic_value.csv` |
| Why is that number grounded/provisional/proxy/missing? | `crop_economic_value_README.md`, then this index section 5 |
| What was the old perennial value/age derivation? | `crop_value_age.csv` and `SOURCES.md` |
| What actual Milton dollars were paid? | `rma_milton_county_crop_claims.csv` |
| What published citrus production changed? | `nass_citrus_production_comparison.csv` |
| How does the current dollar Agent compare with Citrus insurance? | `milton_citrus_insurance_validation_2026-08-12_parcel_v4/report.html`, `README.md`, `validation_metrics.json`, and `county_comparison.csv` |
| How stable is the current Agent under a fresh identical-input repeat? | `milton_citrus_insurance_validation_2026-08-12_parcel_v4/repeatability_metrics.json`, `run_comparison.csv`, and `county_repeatability.csv` |
| Why did the v4 repeat not materially improve? | `milton_citrus_insurance_validation_2026-08-12_parcel_v4/no_change_diagnosis.json`, `driver_segment_repeatability.csv`, and `report.html` |
| Did the wind/flood semantics and component-pathway treatment improve the Milton Citrus hazard-to-loss relationship? | `milton_citrus_insurance_validation_2026-08-14_parcel_v5_hazard_treatment/report.html`, `hazard_treatment_metrics.json`, and `analysis_validation.json` |
| Does RMA insuring roughly one-half of tree value explain the Agent tree mismatch? | `milton_tree_insurance_value_bridge_2026-08-12/tree_insurance_value_bridge_metrics.json`, `tree_insurance_value_bridge.csv`, and `README.md` |
| Are the Citrus tree and fruit values themselves reasonable, and does the default Agent expose an RMA basis? | `citrus_value_validation_2026-08-13/report.html`, `metrics.json`, and `county_exposure_audit.csv` |
| Where are the complete logs and integrity checks for each validation run? | `VALIDATION_RUN_LOGGING.md`, then the run directory's `run_manifest.json`, `log_quality.json`, `cohort_trace_index.csv`, `traces/`, and `file_inventory.json` |
| Where is the full Milton statewide parcel loss map output? | `milton_statewide_loss_2026-08-13_v1/README.md`, `artifact.json`, `county_loss.json`, and `parcel_loss.sqlite` |
| Does the full statewide Milton map have positive association with insurance payments? | `milton_statewide_insurance_correlation_2026-08-13/report.html`, `correlation_metrics.csv`, `data_quality.json`, and `statewide_insurance_correlation.ipynb` |
| What did the previous Agent run produce? | `milton_citrus_insurance_validation/README.md` and `county_comparison.csv` |
| How broad is the uploaded Excel reference? | `milton_reference_coverage_report/plant_group_coverage.csv` |
| Where is the complete local Quick Stats snapshot? | Section 4 of this index |
