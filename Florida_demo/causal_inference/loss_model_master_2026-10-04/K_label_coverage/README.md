# K. Label coverage: the share of RMA payments in total federal disaster compensation (2026-10-04)

Purpose: quantify the definition gap of "insurance payment ≠ agricultural loss", give the RMA coverage share by event, and serve as the basis for converting the insurance definition to one closer to actual loss.

Data: all disaster-type programs in FL, GA and AL in the FSA Farm Payment Files FY2017–FY2025 (`aggregate_fsa_fl_ga_al.py` → `fsa_fl_ga_al_by_county_program_year.csv`), set beside the event-month hurricane-type payments of the nine-state RMA panel (`event_compensation_stack.csv`).
Crop compensation = RMA hurricane payments + WHIP/WHIP+ + ERP + SDRP + NAP + TAP. ELAP/LFP/LIP are livestock and ECP is infrastructure, listed separately and not counted.

| Event | State | RMA hurricane | WHIP | ERP | SDRP | NAP | TAP | Crop total | **RMA share** | ELAP |
|---|---|---|---|---|---|---|---|---|---|---|
| Irma 2017 | FL | 100.3 | 172.3 | | | 14.0 | 19.3 | 305.9 | **0.33** | 8.1 |
| Michael 2018 | GA | 163.5 | 14.6 | | | 3.0 | 0.4 | 181.4 | **0.90** | 2.9 |
| Michael 2018 | FL | 24.3 | 6.4 | | | 7.7 | 1.4 | 39.9 | 0.61 | 6.1 |
| Sally 2020 | FL | 16.4 | 0.1 | 40.1 | | 2.9 | 1.5 | 61.1 | 0.27 | 8.6 |
| Ian 2022 | FL | 178.3 | | 47.5 | | 5.1 | 6.6 | 237.4 | 0.75 | 44.4 |
| Idalia 2023 | FL | 3.8 | | | 12.9 | 6.9 | 5.8 | 29.4 | 0.13 | 37.6 |
| Helene 2024 | GA | 67.1 | | | 60.3 | 9.5 | 10.1 | 147.0 | 0.46 (lower bound) | 14.3 |
| Milton/Helene/Debby 2024 | FL | 127.8 | | | 18.5 | 3.7 | 1.6 | 151.6 | 0.84 (lower bound) | 61.4 |

Units are $M. The SDRP for the 2024 disasters only started paying in July 2025, the FY2025 file contains only the first two months, and the FY2026 file has not been released, so the Helene and Milton shares are upper bounds and the totals are lower bounds.

## Reading
- The RMA coverage share ranges from 0.13 to 0.90 across events and **is not a constant**. Michael in Georgia (cotton and peanut, high insured rate) 0.90. Irma in Florida (nurseries, tropical fruit, vegetables, many uninsured) 0.33. Idalia (north Florida, mainly livestock losses) 0.13.
- This explains the confirmation result of J: Michael-GA is almost entirely in RMA, so the total ratio of the wind model of 0.83 is close. For Helene-GA the RMA is less than half of the total compensation, and a considerable part of the model's 3.2-fold overestimate against RMA is losses the label missed.
- But total compensation is still not loss: the formulas of WHIP/ERP/SDRP are themselves computed with coefficients on the RMA payment or expected production value and have payment caps. Compensation is a lower bound on loss, and the upper bound is unknown.

## Uses
1. As a conversion from "insurance-equivalent definition → federal compensation definition": d_comp = d_RMA / RMA share, stratified by event type (insured rate, crop composition), and not one global constant.
2. As a joint label: the crop compensation total by county × program year (RMA + WHIP/ERP/SDRP + NAP + TAP) can replace RMA alone as the outcome and covers the uninsured part. The limitations are that FSA has only the program year and no month, county names include merged offices, and ERP/WHIP are not independent of RMA.
3. Only NASS production is truly independent of the compensation system (see L).

Outputs: `aggregate_fsa_fl_ga_al.py`, `fsa_fl_ga_al_recipient_level.csv.gz`, `fsa_fl_ga_al_by_county_program_year.csv`, `fsa_aggregate_provenance.json`, `event_compensation_stack.csv`.
