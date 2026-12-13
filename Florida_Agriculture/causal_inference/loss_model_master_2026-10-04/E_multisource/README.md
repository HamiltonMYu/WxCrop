# E. Direction four: multi-source observation model

Date: 2026-10-04. Each source has one observation equation and is modeled separately, not averaged into a single silver loss%.

## Observation equations
| Source | Observed quantity | Relation to latent loss rate d | Role |
|---|---|---|---|
| RMA COL + SOB | County × crop × plan × month loss cost | LC = Σ_k w_k max(0, d−(1−c_k))/c_k. Zeros are left-censored | Absolute anchor (C/F) |
| NASA HLS NDVI/NDMI/NBR differencing | Relative parcel disturbance | Monotone but scale unknown. Only the within-county relative ranking is kept | Within-county allocation |
| NASS county yield (FCS) | County season production | Total seasonal change = event + other shocks + forecast error | Aggregate check, not used in training |
| FSA TAP | County × program-year tree assistance amount | Cost share for tree death/replanting, independent of RMA. Contains HLB background | Candidate anchor for the tree component |
| FSA WHIP(2017)/NAP | County × program-year amount | WHIP is residual compensation on top of insurance, covering the uninsured | Scale check |

## E1. Milton citrus: EO recalibration against RMA (no longer using NASS 20%)
`milton_eo_vs_rma_censored_recalibration.py` → `milton_county_eo_vs_rma_implied_d.csv`, `milton_eo_vs_rma_summary.json`

- RMA 2025 insurance-year citrus (plans 50/90), loss month 2024-10: statewide liability $272.9M, payments $112.3M, loss cost 0.41. 10 counties have coverage and payments.
- The d_RMA obtained by inverting each county's coverage-level mix is 0.52–0.68, extremely compressed between counties: because 44% of liability is at 50% coverage, loss costs of 0.2–0.54 all correspond to d≈0.6.
- **Spearman between the EO county-level value-weighted damage rate and d_RMA = 0.05**. The Spearman between EO loss amount and RMA payment amount = 0.92.
  The conclusion agrees with the finding of August: the county-level EO signal comes from area/value scale and not from the damage rate. The scale factor of 2.9 obtained by anchoring EO to RMA has no ranking support and cannot be used.
- 15 counties with EO labels have no 2025 citrus coverage record, so RMA cannot verify anything there.

**Decision for E**: HLS differencing cannot provide a verifiable county-level damage rate on Milton citrus. It can only continue as a hypothesis for within-county relative allocation and must be marked "unverified".
For EO to become a calibratable source, parcel-level insurance-unit labels or adjuster records are needed, and public data does not have them.

## E2. FSA payment files: downloaded and aggregated
`fsa_payments/download_and_aggregate.sh`, `aggregate_fl_programs.py` → `fsa_payments/fl_disaster_program_payments_by_county_programyear.csv` (county × program × program year), `…_recipient_level.csv.gz`, `aggregate_summary.json` (file SHA-256, row counts).
Nine xlsx files for FY2017–FY2025 (fsa.usda.gov needs HTTP/1.1 for a complete download. FY2016 and earlier were not fetched). 16,081 itemized Florida disaster-program records.

| Program | Program-year amount (Florida, $M) | Counties | Reading |
|---|---|---|---|
| TAP tree assistance | 2014 1.0 · 2015 0.8 · 2016 4.7 · **2017 19.3** · 2018 1.4 · 2019 1.0 · 2020 1.5 · 2021 0.7 · **2022 6.6** · 2023 5.8 · 2024 1.6 | 2017: 28. 2022: 17 | The non-storm-year baseline of $1–1.5M is background such as HLB. The 2017 peak is dominated by Dade/Monroe ($11.5M, tropical fruit), and in the citrus counties Polk is $1.7M and Hardee $0.6M. The 2022 peak is in Palm Beach, Dade, Lee, Collier |
| WHIP 2017 | **172.3** | 53 | Residual compensation on top of Irma insurance. The county-level scale signal is strong |
| WHIP+ 2018/2019 | 6.4 / 5.4 | 17 / 14 | Michael footprint |
| NAP | 2017 14.0 · 2018 7.7 · 2019 8.7 · 2022 5.0 · 2023 6.9 | 10–37 | Uninsurable crops, no cause field |
| ERP | 2020 40.1 · 2021 68.3 · 2022 47.5 | — | Not independent (a multiple of RMA/NAP) |
| ELAP | 2022 44.4 · 2023 37.6 · 2024 61.4 | — | Livestock/bees/aquaculture, not crops |

**Judgment on usability for the tree component**: TAP can serve as an independent county-level observation of "fixed plant value loss", with three limits. The program year is not the loss year (payment can be delayed 1–3 years, and `Accounting Program Year` is the loss year). The amount is compensation within a cost-share cap and not the tree value. Florida citrus TAP is mostly for HLB dead trees, so the non-storm-year baseline must be subtracted. The proposed observation equation: TAP(c, y) − baseline(c) ≈ κ · Σ_parcel V_fix · d_asset, with κ determined by the TAP rate schedule and not freely fitted.


## E3. Label-expansion study (2026-10-04 afternoon)
| Candidate | Result | Conclusion |
|---|---|---|
| RMA 1989–2003 backcast | 37 insurance years are already available locally. Total hurricane-type payments before 2004 are only $20.7M, weather-type $82M, 283 positive county-months. Most old files lack loss years. ERA5 gusts have a Florida daily grid from 1940, while AORC rain and NWM ponding are available locally only from 2003-12 | Small gain, high cost, not a priority |
| NASS county-level citrus production 1998-99 … 2024-25 | A panel of total citrus boxes has been built for 27 seasons and 29 county names, with the orange/grapefruit split from 2008-09. The county footprints of the five hurricane seasons 2004-05, 2005-06, 2017-18, 2022-23, 2024-25 are clear and each different | **The most valuable new label**: unaffected by deductibles and covers the two seasons 2004/2005 that RMA lacks. See `nass_citrus_county_panel/README.md` |
| UF/IFAS, FDACS county-level reports before 2017 | UF/IFAS EIAP exists only from Irma, with no 2004–2016 county reports. Only scattered county-level numbers from NCEI/FDACS/NWS can be found (Charley, Frances/Jeanne, Katrina, Wilma, Matthew) | Cannot be extended into a panel, and serves only as check points for the 2004/2005 citrus anomalies. See `uf_reports/README.md` |
| NOAA StormEvents | Rejected on September 28 | Not reopened |
