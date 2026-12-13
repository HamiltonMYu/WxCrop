# NASS county-level citrus production panel 1998-99 … 2024-25 (27 seasons)

Date: 2026-10-04. Purpose: give the citrus production track a county-level outcome variable unaffected by insurance deductibles, covering the 2004 and 2005 hurricane seasons outside RMA.

## Sources and parsing
- 1998-99 … 2007-08: NASS "Florida Citrus Summary" (`sources/cs*.pdf`), the inside-cover "Citrus Production by County" list, with total citrus boxes only. `parse_old_citrus_summary_county_totals.py`.
  From 2000-01 there is a printed Total, and the difference between the county sum and the Total is 0 in every season. 1998-99 and 1999-00 have no Total row.
- 2008-09 … 2024-25: NASS "Florida Citrus Statistics" (`sources/fcs*.pdf`, `FCS*.pdf`), "Citrus Production by County, by Type", with oranges (NV/Valencia), grapefruit and tangerines listed separately. `parse_fcs_county_production_panel.py`.
  The county sum for oranges differs from the printed state total by ≤ 18 thousand boxes (caused by (D) suppression), and is 0 otherwise.
- Merged: `county_all_citrus_production_panel_1999_2025.csv`, 27 seasons × 29 county names (Dade, Palm Beach and Martin drop out later. Other is the merged small counties), containing the log change per season and hurricane-season labels.

## County-level signal of hurricane seasons (log change of total citrus boxes, negative is a decline)
| Season | Storm | Spatial footprint |
|---|---|---|
| 2004-05 | Charley / Frances / Jeanne | East coast and center: Indian River −1.42, St. Lucie −1.41, Hardee −0.77, DeSoto −0.75, Polk −0.53. Hendry −0.13, Collier −0.09 |
| 2005-06 | Wilma (with Dennis/Katrina) | South: Charlotte −1.00, Palm Beach −0.85, Hendry −0.63, Collier −0.54. The center rebounds +0.1 to +0.4 |
| 2016-17 | Matthew / Hermine | East coast −0.3 to −0.4 (mixed with the HLB downward trend) |
| 2017-18 | Irma | Southwest: Lee −0.92, Charlotte −0.88, Collier −0.86, Hendry −0.83. Polk −0.23 |
| 2022-23 | Ian / Nicole (+ 2022-12 freeze) | Statewide −0.6 to −1.5 |
| 2024-25 | Milton (+ Debby/Helene) | Collier −0.91, DeSoto −0.83, Hendry −0.70, Hardee −0.56. Polk −0.02 |

The footprints of the different storms are clearly different. This is spatial variation that county-level weather exposure can explain, and it is the two seasons 2004 and 2005 that the RMA panel lacks.

## Basis and limits as a label
- Outcome = the anomaly of county × season total citrus production relative to a counterfactual baseline. The baseline must use county fixed effects + county-specific trends (HLB has caused a long-term decline since 2005) or neighboring non-hurricane seasons.
- Total seasonal change = hurricane + freeze (2009-10, 2010-11, 2022-12) + disease + abandoned groves, and a single season cannot be attributed automatically. 2022-23 in particular is mixed.
- 1998-99 … 2007-08 have only total citrus, with no orange/grapefruit split. The split exists from 2008-09.
- This is county-aggregate production and not parcel observation. Merged Other counties and (D) suppressed cells must be kept as missing.
- Mapping of hurricane month to season: storms in the first half of the season (August–October) correspond to `season_end_year = storm year + 1`, consistent with the split of the RMA citrus commodity year (≥ March, up to March of the next year).

## Next step
Use this panel as the outcome of the citrus production track, in parallel with the censored RMA model of C: the same county-level weather exposure predicts the production anomaly and the insurance loss cost separately, and direction and magnitude are compared.
