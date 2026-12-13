# BG — the dry-heat index over October–March (2026-12-10)

The dry-heat index of `Agents/County_Daily_Drought.py` runs over two half-years since 2026-12-10: April–September as before, and October–March with the same formula, parameters and tier boundaries, the short deficit over December–March and the heat term at its floor of zero. These two scripts are the checks behind that choice. They read the inputs of `AP_drought_heat/` and change no model, parameter or product.

| Check | Script → result | Result |
|---|---|---|
| Heat term in winter | `half_year_check.py` → `half_year_check.json` | The standardised 30-day heat is undefined on 79.1% of January county-days and reaches 216.9, because degree-days above 32 °C are absent from December to March. With heat over December–March the index exceeds 6 on 1,125 of 184,786 county-days and reaches 5.0e10. The heat term therefore stays at zero, the value it has in April and May. |
| October–March index against the U.S. Drought Monitor (67 counties, October 2004 to March 2026) | same | Label: D2 or worse over at least half the county. Weeks: AUC 0.828 in October–December (19,363 county-weeks), 0.900 in January–March (19,028). Half-years (label in at least a quarter of the weeks, value on 31 March, 1,474 county-half-years): AUC 0.858, against 0.765 for April–September computed the same way (value on 30 September, 2004–2025, 1,474). |
| Tier shares of the end value | same | 31 March: 59.1%, 29.9%, 11.1%, 0.0% (baseline, elevated, likely, severe). 30 September: 40.4%, 28.6%, 22.3%, 8.7%. |
| Tiers against labels | `winter_tier_labels.py` → `winter_tier_labels.json` | Share of drought half-years by winter tier 2.9%, 16.0%, 57.8% (871, 437, 166 half-years), against 5.9%, 9.8%, 13.3%, 61.7% for the four April–September tiers. Field-crop payouts above 100,000 USD recorded in October–March stay below 10% in every winter tier. |

In the result files `A0` is the adopted form, `A` the form with heat over December–March and `C` the slow deficit alone.

`AP_drought_heat/county_daily_features.csv.gz` is rebuilt by `AP_drought_heat/build_county_daily.py` and is not in git.
