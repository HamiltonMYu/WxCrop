# Availability check of FSA county-level disaster-program payment data (2026-10-04)

The source check was done by a sub-agent of this session (curl/WebFetch only, nothing written into the project). Result: **FSA does not publish county-level summary tables for TAP/NAP/ERP/WHIP+/ELAP, but it publishes free "Farm Payment Files" itemized by payee (one xlsx per fiscal year and state group), containing the FSA administrative county, program code/description, program year, amount and payment date. They can be aggregated locally to county × program × program year.** The files contain no crop, no disaster event and no cause of loss.

- Entry point: https://www.fsa.usda.gov/tools/informational/freedom-information-act-foia/electronic-reading-room/frequently-requested/payment-files (HTTP 200. fsa.usda.gov times out for WebFetch, and curl with a browser UA works). FY2004–FY2025.
- Direct links verified to contain Florida (HTTP 200). FY2025 `…/2026-02/state%20al-id.foia_.na_.pmt25.final_.dt25365.xlsx`. FY2024 `…/2025-01/state%20al-in.foia_.na_.pmt24.final_.dt25002.xlsx`. FY2023 `…/documents/STATE-AL-IN.FOIA.NA.PMT23.FINAL.DT24006.xlsx` (parsed). FY2022 `…/STATE-AL-IN.FOIA.NA.PMT22.FINAL.DT23005.xlsx`. FY2021 `…/state_al_id.xlsx`. FY2020 `…/state-ct-id.foia.na.pmt20.final.dt21008.xlsx` (parsed. Note that the FY2020 AL-CO file does not contain Florida). FY2019 `…/state-al-id.foia.na.pmt19.final.dt20297.xlsx` (parsed). The FY2018 download seems truncated and needs to be downloaded again.
- Columns: State/County FSA Code & Name, payee and address, Disbursement Amount, Payment Date, Accounting Program Code/Description/Year. Filter Florida by State FSA Name. The same program has different codes across years (TAP 2834/2872, NAP 2775/2920, ERP 2436/2437/2438/2446/2447, WHIP 2864, WHIP+ 2888, ELAP 2833), so aggregate by description.

| Program | Independence from hurricane crop loss | Florida scale example |
|---|---|---|
| TAP tree assistance | Independent of RMA payments, a cost share based on inspected tree mortality/replanting. **The only candidate public label for the "fixed plant value" component**. But Florida TAP also pays for HLB (citrus greening) dead trees, so not all of it is hurricane. The program-year peaks of 2017/2022 agree with Irma/Ian | FY2019: 227 payments $8.4M, 25 counties (169 payments are program year 2017). FY2023: 60 payments $2.2M, 15 counties |
| NAP non-insured crop assistance | Independent of RMA, covers uninsurable crops. No cause of loss, so it can only be attributed by program year/county | FY2019: 152 payments $7.4M, 24 counties |
| WHIP / WHIP+ | Partly dependent on RMA: payment = expected value × factor − actual value − RMA/NAP payments. Covers the uninsured | FY2019 WHIP: 2,362 payments $122.0M, 53 counties, all program year 2017 (Irma. Polk 474 payments, Hardee 246, Highlands 211) |
| ERP | **Not independent**: Phase1/Track1 = factor × RMA payment or NAP. Used only as a scale check | FY2023 ERP2: 529 payments $35.6M, 33 counties |
| ELAP | Independent but for livestock/bees/aquaculture, not crops | FY2023: $42.9M, 51 counties (2022 = Ian) |

Could not be verified: EWG farm.ewg.org returns 403 throughout (Cloudflare), and its data is a repackaging of the same FSA records and not an independent source. The ERP Tableau dashboard exists but its dimensions/download were not checked. The FSA Reports page returns 0 rows for ERP/NAP/TAP filters.

**Decision for E**: take the county × program-year amounts of TAP and WHIP (2017 Irma) as two new candidate observation equations. TAP first needs program years aligned with storm years and the non-storm-year baseline level removed (HLB background). The download and aggregation scripts are still to be written, and the products go in this directory.
