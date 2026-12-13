# AX. Nine-state DiD with added rainfall and the wind × rain interaction (2026-10-22)

`policy.json` is written first. `extract_rain.py` (gridMET daily precipitation, mean over grid points within the county, 2004–2024, cached in `rain/`, which can be deleted and is rebuilt by the script) → `run_did_rain.py` → `did_rain_results.json`. The panel is the same as AB (345,000 rows, county × group and state × month fixed effects, clustered by state × year, weighted by insured amount). Rain uses gridMET and not the AORC used in the Florida analysis, because gridMET is daily, covers the whole US and is already used for the dry heat index.

| Sample | Wind × rain (controlling for continuous wind) [CI] | Permutation (200) 95th percentile / p | ATT wind ≥25 | ATT H≥2 (Florida parameters) | H tier (0,1)/[1,2)/[2,4)/≥4 |
|---|---|---|---|---|---|
| Nine states | +0.033 [0.018, 0.048] | 0.011 / <0.005 | +0.078 [0.057, 0.099] | +0.088 [0.071, 0.105] | 0.000 / +0.038 / +0.089 / +0.152 |
| Five states | +0.027 [0.014, 0.040] | 0.011 / <0.005 | +0.077 [0.053, 0.102] | +0.089 [0.068, 0.110] | +0.013 / +0.055 / +0.108 / +0.175 |
| Florida | +0.076 [0.032, 0.119] | 0.036 / <0.005 | +0.133 [0.074, 0.191] | +0.128 [0.083, 0.173] | +0.009 / +0.039 / +0.088 / +0.227 |

All acceptance rules are met. The interaction is positive in the nine-state and five-state samples with permutation p<0.005. The ATT with H≥2 as treatment falls inside the interval of the wind-treatment ATT. The exposure by H tier is monotonic. The gridMET result for Florida (+0.076) is close to the AORC result of AB (+0.066). The interaction across states is about 40–45% of that in Florida.
