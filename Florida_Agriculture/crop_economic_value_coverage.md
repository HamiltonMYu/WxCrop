# Economic-value coverage audit

Audit basis: all non-`none` rows in `crop_lifecycle.csv`, using the crop-first and `cal_key`-fallback lookup implemented by `Agents/Crop_Value_Agent.py`.

| Evidence status | FSAID acres | Share of active acres | Interpretation |
|---|---:|---:|---|
| Grounded | 945,070.5 | 14.441% | Florida observation or directly applicable source |
| Provisional | 643,693.7 | 9.836% | Defensible but older, normalized, or partly cross-state input |
| Proxy | 4,954,708.8 | 75.709% | Species, management system, geography, or basket proxy |
| Missing | 911.0 | 0.014% | No automatic monetary result |
| **Total active** | **6,544,384.0** | **100%** | Excludes Fallow and NonCrop |

Automatic numerical VaR is available for 6,543,473.0 acres, or **99.986%** of active acreage. That high numerical coverage is not the same as high evidentiary quality: statewide Forage/Pasture acreage dominates the proxy category because Florida hay output and establishment cost are being used for heterogeneous grazing systems.

Named crops with no automatic value are **Pongamia (900.2 acres), Persimmon (6.7), Caimito (2.4), and Macadamia (1.7)**. Papaya has seasonal output value but a deliberately zero automatic plant-asset term because no defensible standing-plant replacement value was found. Minor unidentified fruit classes inherit a clearly labeled `OtherFruitTree` proxy.

This audit is enforced by `test_cases/test_crop_value_agent.py`; taxonomy changes that create a second unvalued crop fail the coverage test until the gap is explicitly handled.
