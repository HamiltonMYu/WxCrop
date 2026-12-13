# Crop calendar — provenance & source check

Now backed by **PDF-extracted** official sources (downloaded under `sources/`).

## Sources (downloaded to `Florida_Agriculture/sources/`)
- **VH021.pdf** — UF/IFAS Florida Vegetable Gardening Guide, 2025 revision; **Table 1** (planting dates by N/C/S) was extracted to `VH021_table1_planting_2025.txt`. The guide primarily targets home gardens, so it is a representative input rather than authoritative commercial parcel timing. The March 1994 PDF is archived and not used.
- **CV292.pdf** — UF/IFAS Vegetable Production Handbook of Florida (commercial; 385 pp). Downloaded; full cell-by-cell cross-check still pending.
- **EP450 / EP451 / EP452.pdf** — UF/IFAS Central / North / South Florida Gardening Calendars (ENH1189/1190/1191). Downloaded.
- **AH507_veg.pdf** — USDA NASS Agriculture Handbook 507, *Usual Planting & Harvesting Dates for Fresh Market & Processing Vegetables*; Florida rows. Used as a **second, direct** harvest source — cross-checked against the ASB chart in `calendar_harvest_compare.md` (AH507 ⊆ ASB for all 7 vegetables; potatoes not listed in AH507).
- Field crops: **USDA NASS** Usual Planting & Harvesting Dates (FL, statewide). Harvest for vegetables: **USDA NASS FL Annual Statistical Bulletin** seasons chart — *now downloaded:* `sources/ASB2024_VegetablesMelonsAndBerries.pdf` (2024 ed., "Planting and Harvesting Seasons of Selected Vegetables, Berries, and Melons – Florida", p. E-7).

## Legend
**Region**: viewer codes are assigned by parcel-centroid latitude (`N >= 29.1`, `S <= 27.3`, otherwise `C`). They approximate, but do not implement, UF/IFAS road-based regions. `all` is region-independent. Months read seasonally (may wrap year).

## Table

| Crop | Region | Lifecycle | Planting months (ours) | Planting source (what we used) | Reference planting window | Planting in window? | Harvest months (ours) | Harvest source (what we used) | Harvest from official source? |
|---|---|---|---|---|---|---|---|---|---|
| Tomatoes | N | annual | Mar; Aug | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Feb–Apr, Aug | ✓ in window | Oct–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| Tomatoes | C | annual | Feb; Sep | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Jan–Mar, Sep | ✓ in window | Oct–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| Tomatoes | S | annual | Sep; Jan | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Aug–Mar | ✓ in window | Oct–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| Peppers | N | annual | Mar; Aug | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Feb–Apr, Jul–Aug | ✓ in window | Nov–Jul | NASS-FL ASB seasons chart | ✓ from official source |
| Peppers | C | annual | Feb; Sep | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Jan–Mar, Aug–Sep | ✓ in window | Nov–Jul | NASS-FL ASB seasons chart | ✓ from official source |
| Peppers | S | annual | Sep; Jan | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Aug–Mar | ✓ in window | Nov–Jul | NASS-FL ASB seasons chart | ✓ from official source |
| MixedVegetables | N | annual | Mar; Sep | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Oct–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| MixedVegetables | C | annual | Feb; Sep | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Oct–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| MixedVegetables | S | annual | Sep; Jan | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Oct–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| Potatoes | N | annual | Jan | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Jan–Mar | ✓ in window | Dec–May | NASS-FL ASB seasons chart | ✓ from official source |
| Potatoes | C | annual | Jan | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Jan–Feb | ✓ in window | Dec–May | NASS-FL ASB seasons chart | ✓ from official source |
| Potatoes | S | annual | Nov | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Sep–Jan | ✓ in window | Dec–May | NASS-FL ASB seasons chart | ✓ from official source |
| SweetCorn | N | annual | Mar; Aug | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Mar–Apr, Aug | ✓ in window | Nov–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| SweetCorn | C | annual | Feb; Sep | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Feb–Mar, Aug–Sep | ✓ in window | Nov–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| SweetCorn | S | annual | Oct; Jan | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Aug–Mar | ✓ in window | Nov–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| SnapBeans | N | annual | Mar; Sep | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Mar–Apr, Aug–Sep | ✓ in window | Nov–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| SnapBeans | C | annual | Feb; Sep | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Feb–Apr, Sep | ✓ in window | Nov–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| SnapBeans | S | annual | Oct; Jan | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Sep–Apr | ✓ in window | Nov–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| Cucurbits | N | annual | Mar; Aug | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Feb–Apr, Jul–Sep | ✓ in window | Oct–Jul | NASS-FL ASB seasons chart | ✓ from official source |
| Cucurbits | C | annual | Feb; Aug | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Jan–Apr, Aug–Sep | ✓ in window | Oct–Jul | NASS-FL ASB seasons chart | ✓ from official source |
| Cucurbits | S | annual | Dec; Jan | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Aug–Mar | ✓ in window | Oct–Jul | NASS-FL ASB seasons chart | ✓ from official source |
| Cabbage | N | annual | Sep; Jan | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Sep–Feb | ✓ in window | Nov–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| Cabbage | C | annual | Sep; Jan | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Sep–Jan | ✓ in window | Nov–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| Cabbage | S | annual | Oct | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Sep–Jan | ✓ in window | Nov–Jun | NASS-FL ASB seasons chart | ✓ from official source |
| Strawberries | N | annual | Oct | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Oct–Nov | ✓ in window | Dec–Apr | NASS-FL ASB seasons chart | ✓ from official source |
| Strawberries | C | annual | Oct | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Oct–Nov | ✓ in window | Dec–Apr | NASS-FL ASB seasons chart | ✓ from official source |
| Strawberries | S | annual | Oct | UF/IFAS VH021 2025 Table 1 (PDF-extracted; home-garden) | Oct–Nov | ✓ in window | Dec–Apr | NASS-FL ASB seasons chart | ✓ from official source |
| FieldCorn | N | annual | Mar | USDA NASS Usual Dates (FL, statewide) | Mar–May | ✓ in window | Aug–Sep | USDA NASS Usual Dates (FL) | ✓ from official source |
| FieldCorn | C | annual | Mar | USDA NASS Usual Dates (FL, statewide) | Mar–May | ✓ in window | Aug–Sep | USDA NASS Usual Dates (FL) | ✓ from official source |
| FieldCorn | S | annual | Feb | USDA NASS Usual Dates (FL, statewide) | Mar–May | ⚠ Feb outside; deliberate (S Florida earlier than statewide window) | Aug–Sep | USDA NASS Usual Dates (FL) | ✓ from official source |
| Cotton | N | annual | Apr | USDA NASS Usual Dates (FL, statewide) | Apr–Jun | ✓ in window | Oct–Nov | USDA NASS Usual Dates (FL) | ✓ from official source |
| Cotton | C | annual | Apr | USDA NASS Usual Dates (FL, statewide) | Apr–Jun | ✓ in window | Oct–Nov | USDA NASS Usual Dates (FL) | ✓ from official source |
| Peanuts | N | annual | Apr | USDA NASS Usual Dates (FL, statewide) | Apr–Jun | ✓ in window | Sep–Nov | USDA NASS Usual Dates (FL) | ✓ from official source |
| Peanuts | C | annual | Apr | USDA NASS Usual Dates (FL, statewide) | Apr–Jun | ✓ in window | Sep–Nov | USDA NASS Usual Dates (FL) | ✓ from official source |
| Peanuts | S | annual | Apr | USDA NASS Usual Dates (FL, statewide) | Apr–Jun | ✓ in window | Sep–Nov | USDA NASS Usual Dates (FL) | ✓ from official source |
| Soybeans | N | annual | May | USDA NASS Usual Dates (FL, statewide) | May–Jul | ✓ in window | Oct–Nov | USDA NASS Usual Dates (FL) | ✓ from official source |
| Soybeans | C | annual | May | USDA NASS Usual Dates (FL, statewide) | May–Jul | ✓ in window | Oct–Nov | USDA NASS Usual Dates (FL) | ✓ from official source |
| Sugarcane | all | semi-perennial | Oct | USDA NASS Usual Dates (FL, statewide) | Sep–Jan | ✓ in window | Oct–Mar | USDA NASS Usual Dates (FL) | ✓ from official source |
| SmallGrains | N | annual | Nov | USDA NASS Usual Dates (FL, statewide) | Oct–Dec | ✓ in window | May–May | USDA NASS Usual Dates (FL) | ✓ from official source |
| SmallGrains | C | annual | Nov | USDA NASS Usual Dates (FL, statewide) | Oct–Dec | ✓ in window | May–May | USDA NASS Usual Dates (FL) | ✓ from official source |
| Citrus | all | perennial | — (no planting) | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Oct–Jun | UF/IFAS / FDOC | ✓ from official source |
| Blueberries | all | perennial | — (no planting) | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Mar–May | NASS-FL ASB seasons chart | ✓ from official source |
| OtherFruitTree | all | perennial | — (no planting) | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Apr–Aug | estimate (no FL official table) | ⚠ estimate (no FL official table) |
| Sorghum | N | annual | Mar | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Jul–Aug | estimate (no FL official table) | ⚠ estimate (no FL official table) |
| Sorghum | C | annual | Mar | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Jun–Jul | estimate (no FL official table) | ⚠ estimate (no FL official table) |
| Hemp | N | annual | Apr | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Aug–Sep | estimate (no FL official table) | ⚠ estimate (no FL official table) |
| Hemp | C | annual | Apr | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Aug–Sep | estimate (no FL official table) | ⚠ estimate (no FL official table) |
| Hemp | S | annual | Mar | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Jul–Aug | estimate (no FL official table) | ⚠ estimate (no FL official table) |
| Forage | all | perennial | — (no planting) | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Mar–Oct | — | n/a |
| Nursery | all | continuous | — (no planting) | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | Jan–Dec | — | n/a |
| Fallow | all | none | — (no planting) | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | — | — | n/a |
| NonCrop | all | none | — (no planting) | — (no planting concept) | n/a (perennial / no crop / no official table) | n/a | — | — | n/a |

## Remaining differences (⚠)
- FieldCorn S: ⚠ Feb outside; deliberate (S Florida earlier than statewide window)

## Note on independence
VH021 planting is now the **real extracted table** (not our interpretation). It is still UF/IFAS; for a second, independent agronomic source, CV292 (commercial) and EP450/451/452 are downloaded and can be diffed next.
