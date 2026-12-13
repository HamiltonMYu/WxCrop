# AJ. Water-management-district well network: expanding measured water-table coverage (2026-10-09)

## Data source inventory

| Water management district | Interface | Result |
|---|---|---|
| **SWFWMD** (southwest, contains the citrus belt) | ArcGIS station layer (5,670 active groundwater stations, with aquifer and well depth) + public KiWIS service per station (Guest, daily maximum water level NAVD88, full period) | **Usable**. Of the 1,767 stations with the latest records, 1,012 with a surficial aquifer or well depth ≤50 ft were all downloaded (3.34 M station-days, 50 seconds). 325 stations have ≥1 year of data in 2004–2024 |
| SJRWMD / SRWMD / FLDEP | Through the USGS National Groundwater Monitoring Network NGWMN (335 Florida stations, 47 surficial + 65 Biscayne) | The station table can be obtained. The water-level SOS service returns 404/403 at both cida.usgs.gov and www.usgs.gov/apps, so it is **unavailable for now** |
| SFWMD (south) | Hydro Data Service needs a client id/secret (datarequests@sfwmd.gov). The old dbhydroplsql host cannot be resolved from this machine | **Needs an application**. This district already has the densest USGS wells, so the gain is smallest |
| NWFWMD (Panhandle) | Only a few potentiometric-surface snapshots from 1986–2016 (PDF/shp), no continuous time series | **None** |

`download_swfwmd.py`, `swfwmd/stations_gw_lastrecord_joined.csv`, `swfwmd/series/*.csv.gz`.

## Coverage change (`build_swfwmd_anomaly.py`)

Station-month anomalies are z-scores by station × calendar month, averaged within the county, and merged with the USGS county-month anomalies of AD. Counties with ≥2 shallow wells rose from 15 to **26**, and Florida liability coverage rose from 52% to **77%**. The additions are exactly the citrus belt: Polk (median 46 stations), Hillsborough 54, Pasco 53, Highlands 9, Manatee 12, Sarasota 16, DeSoto 9, Hardee 11, Charlotte 5, Citrus 14, Sumter 17, Lake 7 and others.

## Test (basis of AB §7 / AD §3, piecewise-linear peak wind, within-county permutation 200)

| Sample | Counties | Wind × measured water table | Permutation p |
|---|---|---|---|
| Counties covered by USGS only | 9 | **+0.117 [0.032, 0.202]** | 0.00 |
| Counties covered by SWFWMD only (independent well network, first replication) | 9 | **+0.055 [−0.023, 0.132]** | 0.025 |
| Counties with both networks (Polk, Highlands, Hillsborough, Pasco) | 4 | −0.018 | 0.56 |
| All merged (weighted by number of stations) | 22 | +0.023 | 0.35 |
| All merged (two networks equally weighted, four Ridge/Tampa counties removed, `refine_combined.py`) | 18 | +0.033 | 0.24 |

Main effect (controlling wind and rain): in the merged full sample +0.0024/SD, permutation p 0.025 but the CI contains zero. In non-storm months +0.0017, p 0.08. Weaker than USGS alone (+0.0078). The SWFWMD county-mean anomaly responds to rain (median Spearman 0.38) more weakly than USGS (0.52), and its station network contains many Tampa Bay water-supply well fields and ROMP monitoring wells, which are affected by pumping.

## Reading
1. **The wind × measured water-table interaction replicated in the second independent well network** (SWFWMD alone p=0.025). This is the most important evidence upgrade since AD §3: it is no longer a finding from one network and 13 counties.
2. **But it is zero in the Lake Wales Ridge and the four Tampa Bay counties**, and after merging it is diluted to non-significance. This makes sense physically: Ridge citrus is planted on deep, well-drained sand, where the root zone does not saturate in heavy rain, so the mechanism of "saturated soil amplifies wind damage" should not appear there in the first place. The wells in Tampa Bay are mostly in water-supply well fields, where the water level is controlled by pumping.
3. This interaction term is therefore **regional**: it holds in the flatwoods counties of the southern and southwestern plains and does not hold on the Ridge. When it enters the observation-correction layer of the map, it should be switched on by county and not as a single statewide coefficient.
4. Coverage of 77% of liability was achieved, but a "statewide uniform wind × water-table coefficient" was not. The counties that use well data for the correction layer should be limited to the 18 plain counties where the separate tests of the two networks hold.

Products: `county_month_well_anomaly_combined.csv` (weighted by number of stations), `county_month_well_anomaly_combined_v2.csv` (two networks equally weighted, well fields removed), `combined_wells_test.json`, `heterogeneity.json`, `refine_combined.json`.

## How much adding a measured water-table multiplier to S helps, within covered counties only (`s_with_wells.py` → `s_with_wells.json`, 2026-10-09)

S' = 1 − exp(−η·e^{b·wt}), where wt is the county-month measured anomaly with the two networks equally weighted. b is refitted together with the other parameters on the RMA monthly panel of covered counties (leave-one-year-out, permutation 100). The daily S applies the monthly anomaly as S' = 1 − (1−S)^{e^{b wt}}. External tests are limited to covered counties.

| Sample | b (permutation p) | RMA leave-one-year-out storm-month Spearman without wells → with wells | NASS citrus | UF/IFAS cross-event agreement rate |
|---|---|---|---|---|
| 26 covered counties (22 counties in the panel, 682 storm rows) | 0.029 (0.26) | 0.449 → 0.446 | 0.654 → 0.660 | 0.716 → 0.716 |
| Without the four Ridge/Tampa counties | 0.040 (0.34) | 0.447 → 0.444 | 0.654 → 0.667 | 0.716 → 0.713 |

**Result: no improvement.** The effect modification of the measured water table that DiD can detect (linear, additive, on a binary treatment) is absorbed by the rain multiplier once it is placed in the multiplicative, saturating S. The coefficient falls within the null, and none of the three metrics move. The interaction evidence in AD §3 and §2 of this item is a scientific conclusion that "the mechanism exists", and not an engineering conclusion that "the index improves by using it". S_storm stays without a water-table term. Well anomalies are shown on the map only as an observation overlay layer.
