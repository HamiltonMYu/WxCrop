# L. Five-state NASS county yield panel: a production-basis gold standard fully independent of insurance (2026-10-04)

Data: Quick Stats API (the key is in the repository .env and is not written into any output), FL/GA/AL/SC/NC × cotton/peanut/corn/soybean, county-level YIELD and PRODUCTION, 2000–2025. `fetch_quickstats_county_yields.py` → `quickstats_county_rows.csv.gz` and `request_registry.csv` (40 requests, SHA-256).
839 county × crop series, 14,733 county × crop × year anomalies with a baseline. In the storm season (June–November) the HURDAT county p90 exposure is ≥25 m/s in 1,640 rows and ≥40 in 126 rows.
Anomaly = log yield − median log yield of the same county and crop in storm-free years within ±6 years. d_prod = 1 − exp(anomaly).

## Yield response to wind exposure (by crop and by event)
| Event | Crop | Counties | Spearman anomaly vs exposure | Mean d_prod at exposure ≥40 | Mean d_prod at exposure <25 |
|---|---|---|---|---|---|
| Michael 2018 | Georgia cotton | 51 | **−0.65** | **0.42** | 0.16 |
| Michael 2018 | AL/FL cotton | 126 | −0.68 | 0.44 | 0.07 |
| Michael 2018 | AL/FL soybean | 112 | −0.48 | 0.30 | 0.01 |
| Florence 2018 | North Carolina soybean | 58 | −0.58 | 0.49 | 0.02 |
| Helene 2024 | Georgia cotton | 48 | −0.33 | 0.23 | — |
| Michael 2018 | Georgia peanut | 40 | −0.19 | 0.01 | −0.02 |
| All events | Corn | | ≈0 | | |

(A negative Spearman = the stronger the wind, the lower the yield.) Cotton and soybean are at the boll opening / maturity stage in September–October, and the wind signal is clear. Peanut was mostly already harvested or still in the ground at Michael and has almost no signal. Corn is harvested by August–September and has no signal. The pooled full-sample Spearman of −0.19 is the result of dilution by corn and peanut.

## Cross-source consistency: insurance d and yield d
`cross_source_d_rma_vs_d_prod.csv.gz`: 10,898 county × crop × years with both RMA coverage and NASS yield for the same county, year and crop, of which 383 have exposure ≥33, and 340 of these have positive payments.
- Spearman(d_RMA, d_prod): cotton **0.55**, soybean 0.49, peanut 0.34, corn 0.15, combined 0.39.
- **Median d_RMA / d_prod 1.79** (positive-payment units with d_prod > 0.05). The citrus panel (G) gives 1.94. Two independent crop systems and two different insurance plans both give "insurance-basis loss rate ≈ 1.8–1.9 × production-basis loss rate". This ratio can now serve as a cross-crop definition conversion factor and not as a citrus special case.

## What this means
1. This is the second gold outcome fully independent of insurance, covering five states, four field crops and 21 years, with large events including Michael (GA/AL/FL), Florence (NC), Helene (GA), Irma, Matthew and Idalia. It is not affected by deductibles, insured rates or policy terms.
2. It has a signal only for crops in the field before harvest, so it must be used together with phenology: cotton and soybean are usable, peanut depends on harvest progress, and corn cannot be used. This agrees with the conclusion of v4.
3. It is county-level annual yield with no month. In years with two storms only the joint effect can be computed.
4. Recommendation for definition conversion: "production-basis d" in the product = d_RMA / 1.8 (95% interval to be given by bootstrap). It is more stable than the event-varying RMA share in K because it avoids the interdependence inside the compensation system.

Outputs: `fetch_quickstats_county_yields.py`, `cache/`, `quickstats_county_rows.csv.gz`, `request_registry.csv`, `analyze_yield_panel.py`, `county_crop_year_yield_anomaly.csv.gz`, `cross_source_d_rma_vs_d_prod.csv.gz`, `summary.json`.
