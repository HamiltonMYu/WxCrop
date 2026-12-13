# P. County-level value denominator V for non-citrus crops (2026-10-04)

`build_county_group_value.py` → `county_group_value_2022.csv`: citrus uses the FCS on-tree production value of A. Vegetables and non-citrus fruit use the 2022 Census of Agriculture county-level sales (through the repository's audited insurance_census_panel, suppressed values left blank). The field crop group uses Census crop sales minus fruit, vegetables and horticulture, and the remainder is split by 2022 RMA liability share into sugarcane, peanut, cotton, grains and oilseeds, and tobacco.
State totals: citrus $215 million, vegetables $1.89 billion, non-citrus fruit $1.19 billion, field crops $1.05 billion. 39 counties have a vegetable V.

## Problem found
Dividing the insurance-basis d by κ and multiplying it directly onto the Census V gives a statewide production-basis loss of $804 million for 2024-10. This is far above the insurance-basis $93 million and the UF/IFAS Milton estimate of $428 million. Reasons:
1. RMA coverage covers only a small part of the Census value of that group in that county (Palm Beach vegetables 3%), and the d of a few insured units is extrapolated to the whole Census category.
2. Census "fruit" includes strawberries, blueberries and others, while the RMA other_fruit is only blueberries and avocados. The categories do not correspond.
3. Census sales are annual values, and only a part of them is in the field in October. Although d already includes the phenology weight, V does not.

## Handling
The map module adds a threshold: the production-basis dollar is given only when the RMA liability of that group in the county is ≥ 20% of the Census value. Otherwise it is blank and labeled with insured_share. After gating, 2024-10 is $234 million statewide, dominated by Palm Beach sugarcane at $100 million.
This is still a rough estimate: the production-basis dollar is now credible only for citrus (share >1) and a few vegetable counties.
