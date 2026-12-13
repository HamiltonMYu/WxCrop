# I. Regional expansion: nine-state RMA panel + HURDAT wind exposure (2026-10-04)

Purpose: Florida has only 6 large-storm months carrying 86% of hurricane payments, which is not enough to hold out years that are never looked at. Using **gold labels on the same basis** (RMA payments + coverage-level deductible), AL, GA, LA, MS, NC, SC, TX and VA are added. `policy.json` is frozen before fitting.

## Data
- `acquire_regional_rma.sh`: RMA nationwide Cause of Loss and SOB coverage-level 2004–2025, 44 zip files in total (SHA-256 in `sources/zips.sha256`), nine-state rows extracted.
- `build_regional_label_table.py`: 617 counties, 8 crop groups (rice, wheat, sorghum, onions, peaches, pecans and others newly mapped. Nursery and "All Other Crops" with $34.2 billion liability are not mapped and excluded). All payments are matched to insured units.
- `build_regional_wind_dose.py`: 5 km grid, HURDAT parametric wind exposure for 972 counties, 98 storms, 29,338 county-months.

## Sample size: target reached
| Basis | Florida | Nine states |
|---|---|---|
| Storm months with hurricane-type payments >$1 million | 20 | **58** |
| >$10 million | 9 | **23** |
| >$40 million | 6 | **16** |
| Share of hurricane payments in the top 6 months | 86% | **50%** |
| Total hurricane-type payments | $635 million | **$1.90 billion** (NC 5.5, GA 3.5, TX 1.2) |

## Transferability of the wind response (wind only, hurricane cause only)
- Leave-one-state-out: **FL 1.02, GA 0.99, NC 0.99, AL 0.77, SC 1.25**. The wind response is transferable among these five states. **TX 2.71, LA 1.89, MS 12.9, VA 8.3** are severely over-predicted, so the western Gulf and the small-sample states cannot be shared directly.
- The θ of each crop group fitted on the nine states is almost the same as fitted on Florida alone (citrus 0.50 vs 0.51, cotton 0.54 vs 0.59, peanuts 0.39 vs 0.32), which shows that the wind response learned in Florida is not locally overfitted.
- Nine-state leave-one-year-out: pooled ratio 1.15, wRMSE better than zero in 9/21 years. For the Florida subset: nine-state fit 0.66 vs Florida-only fit 0.78, 2017 0.23 vs 0.26, 2022 0.83 vs 0.86, 2024 0.49 vs 0.52.

This wind-only model with no R and no rain is of course far weaker than v3/v4 (2017 at 0.23 against 0.78 for v3, and the gap is exactly the contribution of R and the non-wind terms). It answers "can the wind exposure-response be shared across states", and the answer is yes for FL/GA/NC/SC/AL.

## What this means
1. Large events go from 6 to 16, and for the first time there is room to **lock a set of events unseen**. The recommendation is to lock the GA segment of 2018 Michael and the GA/NC segment of 2024 Helene as a confirmation set (the LOSO/LOYO of this round already looked at their totals, so when the next round redefines the confirmation set it must exclude the metrics used in this round).
2. The wind term should be fitted jointly on the five states, and the Florida-specific terms (R, rain, ponding, phenology) stay at the Florida level, forming a layered structure of "regional wind prior + Florida correction".
3. TX/LA/MS are not added: Harvey, Ida and the like are dominated by rain and flood, and wind exposure is not the main cause of payments there.

## Not done
The silver layer of NOAA StormEvents and the 353 UF/IFAS county-level records has not been implemented. What they can add are county-level dollar points for 2004–2016 and not the number of large events, so the priority is lower than this item.

Products: `policy.json`, `acquire_regional_rma.sh`, `sources/`, `build_regional_label_table.py`, `regional_cells.csv.gz`, `regional_indemnity_by_cause_month.csv.gz`, `regional_label_summary.json`, `build_regional_wind_dose.py`, `regional_*_wind_dose.csv.gz`, `fit_regional.py`, `regional_universe.csv.gz`, `regional_fold_metrics.csv`, `regional_predictions.csv.gz`, `regional_summary.json`, logs.

## Addendum (2026-11-05): reproducible script `hazard_shares_table.py` for Table 1 of the paper

- Table 1 of the paper (percentage of weather payments by hazard family, Florida and nine states, 2004–2024) previously had no corresponding script. It is now recomputed by `hazard_shares_table.py` from `sources/colsom_<year>_gulfatl.txt.gz` and written to `hazard_shares_table.json`. The filters are the same as in `build_regional_label_table.py` (plan code, paper crop group, county≠999), and the denominator excludes non-weather causes (price, wildlife, disease, insects, mycotoxin).
- This time only the Cause of Loss zips for 2004–2024 were re-downloaded (without sobcov). The SHA-256 of 2004–2021 agrees with `zips.sha256`, and the three files for 2022–2024 have been updated by RMA (different checksums), so the nine-state drought/heat changed from 59.3 to 59.2. `sources/.gitignore` ignores the zips and extracted files.
- Change in family assignment: **Cold Wet Weather moved from excess moisture/flood to freeze/cold**, consistent with the freeze labels `AO_freeze/build_freeze_labels.py` (0.18% of weather payments in Florida, 0.88% in the nine states). New values: Florida 36.6 / 30.1 / 14.4 / 13.1 / 3.4 / 0.9 / 1.6, nine states 5.2 / 20.5 / 4.6 / 59.2 / 4.2 / 5.9 / 0.5.
