# Sources of the crop calendar and stage descriptions

Compiled 2026-10-18 from `crop_calendar.json` (`calendars.*.source / harvest_source / lifecycle_source`, `phenology.entries.*.source_urls`) and `calendar_provenance.md`. Local copies of the main documents are under `Florida_Agriculture/sources/`. The manuscript cites the two most used sources (UF/IFAS VH021 planting dates; USDA NASS Florida season chart); every source is listed here. Authors and years of the UF/IFAS EDIS pages are to be confirmed from each publication.

## Main sources

| Source | Used for | Location |
|---|---|---|
| UF/IFAS Florida Vegetable Gardening Guide (SP 103 / VH021), 2025 revision, Table 1 | planting dates of vegetables and strawberries by north, central and south Florida | https://edis.ifas.ufl.edu/publication/VH021 ; `sources/VH021.pdf`, `sources/VH021_table1_planting_2025.txt` |
| UF/IFAS Vegetable Production Handbook of Florida (VPH / CV292) | commercial vegetable reference (cross-check) | https://edis.ifas.ufl.edu/publication/CV292 ; `sources/CV292.pdf` |
| UF/IFAS Central, North and South Florida Gardening Calendars (EP450, EP451, EP452; ENH1189 to ENH1191) | regional planting reference | https://edis.ifas.ufl.edu/publication/EP450 (EP451, EP452) ; `sources/EP45*.pdf` |
| UF/IFAS Strawberry Production (HS736 / CV134, Chapter 16) | strawberry season | https://edis.ifas.ufl.edu/publication/CV134 |
| UF/IFAS Maturity Curves and Harvest Schedule Recommendations for CP Sugarcane Varieties (SSAGR221 / SC069); the calendar also cites PI207 | sugarcane cycle | https://edis.ifas.ufl.edu/publication/SC069 |
| USDA NASS Florida Agricultural Statistics, Annual Statistical Bulletin 2024, Vegetables, Melons and Berries (planting and harvesting seasons chart) | harvest months of vegetables, strawberries and blueberries | `sources/ASB2024_VegetablesMelonsAndBerries.pdf` |
| USDA NASS Agricultural Handbook 507, Usual Planting and Harvesting Dates for Fresh Market and Processing Vegetables (Florida rows) | second, direct harvest source for vegetables | `sources/AH507_veg.pdf` |
| USDA NASS Usual Planting and Harvesting Dates for U.S. Field Crops (Agricultural Handbook 628), Florida statewide | planting and harvest of field corn, peanuts, cotton, soybeans, sorghum, small grains, sugarcane | USDA NASS publication; edition to confirm |
| Florida Department of Citrus harvest months (with UF/IFAS) | citrus harvest, October to June, Valencia into late spring | document to confirm |
| FSAID 7, 11, 12 and 13 geodatabases (FDACS) | vegetable member weights by region (acreage of identified vegetable crops), crop classes | `sources/FSAID13_2024_Final.gdb.zip`, `sources/fsaid-12.gdb.zip`; https://www.fdacs.gov/Agriculture-Industry/Water/Agricultural-Water-Supply-Planning |

## Sources by calendar entry

| Calendar key | Type | Source | Harvest source | Lifecycle source |
|---|---|---|---|---|
| Tomatoes | annual | UF/IFAS VH021; CV292 | NASS-FL ASB seasons chart | UF/IFAS VH021 / CV292 — annual vegetable |
| Peppers | annual | UF/IFAS VH021; CV292 | NASS-FL ASB seasons chart | UF/IFAS VH021 / CV292 — annual vegetable |
| MixedVegetables | annual | UF/IFAS VH021; CV292 | NASS-FL ASB seasons chart | UF/IFAS VH021 / CV292 — annual vegetables |
| SweetCorn | annual | UF/IFAS VH021; USDA NASS | NASS-FL ASB seasons chart | UF/IFAS VH021 / CV292 — annual vegetable |
| SnapBeans | annual | UF/IFAS VH021 | NASS-FL ASB seasons chart | UF/IFAS VH021 / CV292 — annual vegetable |
| Cucurbits | annual | UF/IFAS VH021; USDA NASS | NASS-FL ASB seasons chart | UF/IFAS VH021 / CV292 — annual vegetables (cucumber/squash/melon) |
| Cabbage | annual | UF/IFAS VH021 | NASS-FL ASB seasons chart | UF/IFAS VH021 / CV292 — annual cool-season vegetable |
| Strawberries | annual | UF/IFAS CV134 | NASS-FL ASB seasons chart | UF/IFAS EDIS CV134 — botanically perennial but GROWN AS AN ANNUAL in Florida (replanted yearly); classified annual for loss purposes |
| Potatoes | annual | UF/IFAS Potato Production Ch.35 | NASS-FL ASB seasons chart | UF/IFAS Potato Production (Ch.35) — cool-season annual |
| FieldCorn | annual | USDA NASS Ag Handbook 628 | USDA NASS Usual Dates (FL) | USDA NASS / UF/IFAS agronomy — annual field crop |
| Peanuts | annual | USDA NASS Ag Handbook 628 | USDA NASS Usual Dates (FL) | USDA NASS / UF/IFAS agronomy — annual field crop (legume) |
| Cotton | annual | USDA NASS Ag Handbook 628 | USDA NASS Usual Dates (FL) | USDA NASS / UF/IFAS agronomy — annual field crop |
| Sorghum | annual | USDA NASS | estimate (no FL official table) | USDA NASS / UF/IFAS agronomy — annual field crop |
| SmallGrains | annual | USDA NASS | USDA NASS Usual Dates (FL) | USDA NASS / UF/IFAS agronomy — annual winter small grains (oats/wheat) |
| Soybeans | annual | USDA NASS Ag Handbook 628 | USDA NASS Usual Dates (FL) | USDA NASS / UF/IFAS agronomy — annual field crop (legume) |
| Hemp | annual | UF/IFAS (emerging) | estimate (no FL official table) | UF/IFAS (emerging) — annual |
| Sugarcane | semi-perennial | UF/IFAS SC069/PI207 | USDA NASS Usual Dates (FL) | UF/IFAS EDIS SC069 / PI207 — semi-perennial: 1 plant-cane + ~2 ratoon crops per stand |
| Citrus | perennial | UF/IFAS; FDOC | UF/IFAS / FDOC | UF/IFAS EDIS citrus — perennial tree (woody, multi-decade) |
| Blueberries | perennial | UF/IFAS blueberry | NASS-FL ASB seasons chart | UF/IFAS EDIS blueberry (southern highbush) — perennial shrub |
| OtherFruitTree | perennial | UF/IFAS | Unknown for mixed species; consult phenology.entries by actual species. | UF/IFAS EDIS — perennial tree fruit (peach/avocado/etc.) |
| Forage | perennial | UF/IFAS forage |  | UF/IFAS EDIS forage (bahiagrass/bermudagrass) — perennial pasture grasses. NOTE: a minority of annual forages (e.g. annual ryegrass, sorghum-sudan) are lumped here. |
| Nursery | continuous | — |  | Controlled-environment, year-round standing stock — no field lifecycle (continuous) |
| Fallow | none | — |  | n/a — no standing crop |
| NonCrop | none | — |  | n/a — livestock/aquaculture/non-crop land |

## Stage descriptions (phenology entries) and their UF/IFAS pages

| Crop | Pages |
|---|---|
| Citrus | [CG091: 2026–2029 Florida Citrus Production Guide: Nutrition Management for Citrus Trees (CMG13)](https://ask.ifas.ufl.edu/publication/CG091) |
| Blueberries | [HS1362: Evergreen Production System for Southern Highbush Blueberries in Florida](https://ask.ifas.ufl.edu/publication/HS1362); [AC031: Florida's Commercial Blueberry Industry (HS742)](https://ask.ifas.ufl.edu/publication/AC031) |
| Mangos | [MG216: Mango Growing in the Florida Home Landscape (HS2)](https://ask.ifas.ufl.edu/publication/MG216) |
| Avocados | [MG213: Avocado Growing in the Florida Home Landscape (CIR1034)](https://ask.ifas.ufl.edu/publication/MG213) |
| Peaches | [HS1413: A Practical Guide for Peach Irrigation Scheduling in Florida](https://ask.ifas.ufl.edu/publication/HS1413); [HS1492: Subtropical Peach Defoliation and Chill Hours](https://ask.ifas.ufl.edu/publication/HS1492) |
| Carambola | [MG269: Carambola Growing in the Florida Home Landscape (HS12)](https://ask.ifas.ufl.edu/publication/MG269); [FE1079: Sample Profitability and Cost Estimates of Producing Sweet Carambola in south Florida](https://ask.ifas.ufl.edu/publication/FE1079) |
| Pongamia | [ST498: Pongamia pinnata: Pongam (ENH657)](https://ask.ifas.ufl.edu/publication/ST498) |
| Pecans | [HS229: The Pecan Tree (HS982)](https://ask.ifas.ufl.edu/publication/HS229); [pecan: pecan](https://gardeningsolutions.ifas.ufl.edu/plants/trees-and-shrubs/trees/pecan/) |
| Grapes | [530: Florida Fresh plant database, entry 530](https://floridafresh.ifas.ufl.edu/PlantDetails/Details/530); [HS100: The Muscadine Grape (HS763)](https://ask.ifas.ufl.edu/publication/HS100) |
| Longan | [MG049: Longan Growing in the Florida Home Landscape (FC49)](https://ask.ifas.ufl.edu/publication/MG049) |
| Dragonfruit | [HS303: Pitaya (Dragonfruit) Growing in the Florida Home Landscape (HS1068)](https://ask.ifas.ufl.edu/publication/HS303) |
| Blackberries | [HS1352: Choosing the Right Blackberry Cultivar in Subtropical Florida](https://ask.ifas.ufl.edu/publication/HS1352) |
| Lychee | [MG051: Lychee Growing in the Florida Home Landscape (HS6)](https://ask.ifas.ufl.edu/publication/MG051) |
| Papaya | [MG054: Papaya Growing in the Florida Home Landscape (HS11)](https://ask.ifas.ufl.edu/publication/MG054); [FP106: Carica papaya: Papaya (FPS106)](https://ask.ifas.ufl.edu/publication/FP106) |
| Persimmon | [HS1493: Postharvest Physiology and Physiological Disorders of Persimmon Fruit](https://ask.ifas.ufl.edu/publication/HS1493); [FY1553: Healthy Harvest: Florida Fruit and Nut Crops (FCS3410)](https://ask.ifas.ufl.edu/publication/FY1553) |
| Mamey | [MG331: Mamey Sapote Growing in the Florida Home Landscape (FC30)](https://ask.ifas.ufl.edu/publication/MG331) |
| Caimito | [HS309: Caimito (Star Apple) Growing in the Florida Home Landscape (HS1069)](https://ask.ifas.ufl.edu/publication/HS309) |
| Macadamia | [MG05200.pdf: The Macadamia (FC9), archival UF/IFAS copy (Malo and Campbell)](https://ufdcimages.uflib.ufl.edu/IR/00/00/33/92/00001/MG05200.pdf) |

Estimates without an official Florida table: sorghum, hemp and mixed tree fruit (`OtherFruitTree`). The map shows every stage as a representative calendar estimate for the region.
