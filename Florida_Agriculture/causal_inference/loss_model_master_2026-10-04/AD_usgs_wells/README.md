# AD. USGS measured shallow-well water levels: does the flooding mechanism exist (2026-10-09)

Purpose: item AC showed that the NWM water table is saturated all year in Florida farm areas and does not express flooding. Measured wells are used to verify two things: whether the true water level is raised in months with large "excess moisture" claims, and whether the measured water-level anomaly carries information in the design test that the NWM variable does not.

## Data
USGS NWIS daily-values service (`waterservices.usgs.gov/nwis/dv`), all Florida groundwater stations 2004–2024, parameters 62610/62611 (water-level elevation), `dv_626.rdb` 99 MB, 2.32 million station-days, 429 stations. `sites_expanded.rdb` contains county, aquifer and well depth. Parameter 72019 (depth below surface) has no daily values in this period. Shallow screening: national aquifer code S100SURFCL (surficial) or N400BISCYN (Biscayne), or well depth ≤50 ft → 285 stations, 1.59 million station-days, with a median measured depth of 4.4 ft (1.3 m), which means Florida water tables are indeed very shallow.
Station distribution: Miami-Dade 153, Alachua 28, Palm Beach 18, Collier 13, St. Lucie 13, Lee 12, Hendry 10, Pasco 7…. There are 15 counties with ≥2 stations, covering 52% of Florida RMA liability.
Feature: for each station, the z-score of the monthly highest water level against that station's climate for the same calendar month, averaged within the county (`county_month_well_anomaly.csv`, 3,003 county-months).

## 1. Was the true water level raised in large claim months outside storm months

The 15 county-months listed in item AC (Hendry, Palm Beach, Collier), measured water-level z-scores:

| Above the county 90th percentile (z≈1) | 2 / 15: Hendry 2020-11 (Eta, z 1.88), Palm Beach 2018-05 (May heavy rain, z 2.08) |
| Near or below normal | 13 / 15, including Palm Beach 2004-08 −0.56 and Hendry 2019-12 −0.68 |

The measurements agree with the NWM judgment: most of these claims are not flooding. In the true flooding months (Eta, May 2018) the measured water level was indeed raised, and the NWM did not tell them apart.

## 2. Design test (basis of AB §7, limited to 13 counties with wells, 4,937 rows, 148 treated county-months, 21 year clusters)

| Sample | Measured water-level anomaly (per SD) | Permutation p (null 95th percentile) | Comparison: NWM h in the same model |
|---|---|---|---|
| All | **+0.0078 [0.002, 0.014]** | 0.00 (0.0026) | h +0.012, wt +0.005, both retained |
| Non-storm months | +0.0036 [−0.000, 0.008] | 0.00 (0.0019) | h −0.000, wt +0.004 |
| Storm months | **+0.083 [0.041, 0.125]** | 0.005 (0.058) | h +0.033 (not significant), wt +0.076 |

Without controlling for rain the coefficients are larger (all +0.0093, storm months +0.064), and after controlling they still exceed permutation: the measured water level carries information beyond rain. The measured water-level anomaly has Spearman 0.30 with monthly total rain, 0.41 with daily maximum rain, and 0.44 with the NWM head.

## Result
1. **The flooding mechanism is real and measurable in Florida**: a raised measured water level still raises the loss rate after controlling for wind and rain, by +8 percentage points per standard deviation within storm months. That is about 1/5 of the +38 for wind and twice as strong as the 1/10 of NWM h.
2. **But it is not the explanation for large claims in non-storm months**: among the 15 largest county-months only 2 have a water-level anomaly. The other 13 are either disease and harvest delay under continuous overcast and rain, or not excess moisture at all (Hendry 2021-04 and 2022-04 are dry season).
3. **Data-source limit**: wells cover only 15 counties and 52% of liability. The citrus belt (Polk, Highlands, DeSoto) and the Panhandle field-crop area have no shallow well or only 1, so a statewide feature cannot be built. It can serve as a check and a local feature and cannot replace d.
4. The implication for S is unchanged: the flooding axis needs measured or remotely sensed "water level / inundation" and not the NWM. In counties without observations, the flooding axis degrades to rain.

Products: `parse_wells.py`, `test_wells.py`, `shallow_wells_daily.csv.gz`, `county_month_well_anomaly.csv`, `wells_test.json`.

## 3. Effect modification of wind × measured water level (2026-10-09, `test_wells_interaction.py` → `wells_interaction.json`)

Same 13-county panel, treatment T = wind ≥25 m/s, the permutation null shuffles the water-level anomaly within county and recomputes the interaction term.

| Model | Interaction term | Permutation p |
|---|---|---|
| T + measured water level + T×measured water level | +0.140 [0.073, 0.207] | 0.00 |
| T×measured water level after adding continuous wind, continuous rain and their interactions with T | **+0.068 [0.015, 0.121]** | **0.015** (null 95th percentile 0.053) |
| Same model with the measured water level replaced by NWM h: T×h | +0.021 [−0.058, 0.101] | 0.54 |

Reading: in storm months each standard deviation of higher measured water level adds about 7 percentage points to the loss effect of wind. This is direct evidence that "crops on saturated soil are more easily damaged by wind", consistent with agronomy. When the variable is replaced with the NWM head, the same interaction term disappears. The non-significant T×h in AB §6 does not mean it does not exist physically. It means the NWM h does not measure flooding accurately, and product terms are attenuated by measurement error more severely than main effects.
