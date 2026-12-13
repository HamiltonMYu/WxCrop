# Parcel crop economic-value registry

`crop_economic_value.csv` supplies numeric value-at-risk inputs to the crop-damage workflow. It does not replace `crop_value_age.csv`: the older file describes the perennial standing-asset fraction and age profile, while this registry records absolute dollars per acre.

## Accounting boundary

The runtime registry defines the Agent's single economic value basis. RMA
liability, coverage elections, deductibles, and indemnity are not alternative
runtime bases and must not appear in the default Agent result. A validation
workflow may construct an `rma_liability_basis` after inference solely to make
an insurance comparison; that derived quantity is never fed back into the
Agent prediction.

- `seasonal_value_usd_per_acre` is expected gross crop output for one crop/season. It is not profit and is not multiplied by seasonal progress. Growth stage changes the biological loss fraction, while a lost fruit or yield share is valued against expected harvest output.
- `asset_value_*_usd_per_acre` is standing perennial plant, establishment, or nursery-inventory value. Land, buildings, irrigation, machinery, and unrelated infrastructure are excluded unless a source cannot separate them; any such limitation must be stated in `notes`.
- Annual crops have zero standing-plant asset after the season. Nursery inventory is entirely an asset term and has zero seasonal crop term.
- The damage estimate is `seasonal VaR × seasonal damage + asset VaR × asset damage` for each lower/central/upper scenario.

## Lookup and evidence rules

1. A specific FSAID `Crop` row takes precedence over its `cal_key` row.
2. A `cal_key` row is the fallback for rotations, mixed labels, and crops without a specific value.
3. `grounded` means a Florida observation or a directly applicable insurance/extension value is available. `provisional` identifies a defensible but older or partially normalized estimate. `proxy` means another geography, species, or basket was used. `missing` prohibits an automatic monetary estimate.
4. Caller-supplied parcel VaR always takes precedence over the registry.
5. `v_fix` is used only to place a perennial parcel within sourced low/high plant-asset values. It does not turn a proxy into ground truth.

The 2024 Florida NASS values were computed from the locally archived Quick Stats survey rows by dividing the latest statewide annual `PRODUCTION, MEASURED IN $` value by `AREA HARVESTED`. Blended rows document their component basket. The Nursery value uses 2024 RMA Summary of Business liabilities normalized for coverage level; 2024 NASS floriculture sales per FSAID nursery acre provide an independent order-of-magnitude check, not an interchangeable inventory definition.

## Known gaps

- `Pongamia`, `Persimmon`, `Caimito`, and `Macadamia` remain intentionally missing. UF/IFAS explicitly reports that caimito production figures do not exist; the other named crops lack an authoritative Florida enterprise output and standing-tree dollar pair.
- Papaya has a UF/IFAS crop-output anchor but no defensible standing-plant replacement value, so its automatic asset term is zero and is explicitly flagged.
- Generic `OtherFruitTree`, `OtherGroves`, `TropicalFruit`, and several minor berries use named proxy systems. Their dollar estimates should be aggregated and reported separately from grounded rows.
- Parcel-specific yield, planting density, insured inventory, and actual sales override statewide averages when available.
