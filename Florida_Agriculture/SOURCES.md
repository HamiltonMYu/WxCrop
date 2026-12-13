# Crop Vulnerability Parameters — Master Source Table

> This file documents the older dimensionless value/age fraction. Absolute seasonal and plant-asset dollars now live in `crop_economic_value.csv`, with accounting rules in `crop_economic_value_README.md` and an acreage-weighted quality audit in `crop_economic_value_coverage.md`. The automatic monetary workflow permits explicitly labeled proxies; those proxies must not be read as grounded measurements.

Every parameter for the crop **vulnerability index** (`v = fix + (1−fix)·p`, fix ∈ [fix_floor, fix_ceiling]
over unknown tree age) and where it comes from. Status: **G** = grounded (cited value) · **P** = provisional
(some input estimated) · **S** = structural (follows from the definition; not data, not a guess) ·
**M** = MISSING (not sourced, not guessed).

**Coverage as of 2026-07-17: 99.69% of standing acreage** (5,785,209 ac) has a fix. The remaining **17,902 ac
(0.31%)** is all in OtherFruitTree, and **14,617 ac of it (OtherGroves 13,912 + TropicalFruit 592 + Berries 113)
carries no species identity** — those are generic labels, so they stay **permanently MISSING** by the
no-fabricated-proxy rule. Only ~3,285 ac is nameable-and-sourceable.
Planting/harvest calendar sources are in `calendar_provenance.md` (separate). Values feed `crop_value_age.csv`.

## Master summary (one row per crop group)
| Crop group | profile | fix_floor | fix_ceiling | maturity (yr) | lifespan (yr) | overall |
|---|---|---|---|---|---|---|
| **Citrus** | 1 | **0.67** (G) | **0.88** (G) | ~10 (G) | pre-HLB 30–50 (P); post-HLB M | mostly G |
| **Blueberries** | 1 | **0.20** (G) | **0.66** (G) | 4 (G) | 8–10 (G) | fix G (insurance basis, now ≈ citrus) |
| **Sugarcane** | 2 | **0.19** (P) | **0.33** (P) | ~1 (G) | 3–4 (G) | age G; fix P (archival FL + LA proxy) |
| **OtherFruitTree** | 1 | M | M | 1–12 range (G) | 8–80+ range (G) | lumped; denom sourced, numerator M |
| **Forage** | 3 | **0.20** (G) | **0.59** (G) | 1–2 (G) | M | fix G (range = mgmt intensity, not age) |
| **Nursery** | continuous | **1.0** (S) | **1.0** (S) | N/A | N/A | **S = structural** (plant IS the product) |
| *Avocados* (species row) | 1 | **0.56** (G) | **0.79** (G) | 7 (G) | 80+ (G) | tier-1 RMA tree value |
| *Pecans* (species row) | 1 | **0.71** (P) | **0.86** (P) | 8–12 (G) | 50–75+ (G) | tier-1 RMA Pecan Tree (GA proxies) |
| *Mangos* (species row) | 1 | **0.40** (G) | **0.66** (G) | 5–7 (G) | 40+ (G) | tier-1 RMA FFT tree value |
| *Carambola* (species row) | 1 | **0.36** (G) | **0.58** (G) | 3–5 (G) | 25–30 (G) | tier-1 RMA FFT tree value |

---

## Sourcing hierarchy (decided 2026-07-17)
For **fix = plant value / (plant value + crop value)**, source each input in this order. **No fabricated
fallback for the long tail** — if neither tier applies, the value stays **MISSING** (the map shows
"missing parameters"). Affected long-tail crops are all < 150 ac, so this does not move any aggregate.

- **Denominator (crop value): always the RMA-insurance crop value** where it exists (price election × APH, or
  RMA reference) — uniform basis across crops. Falls back to NASS value or UF/IFAS gross revenue if no election.
- **Numerator (plant value):**
  - **Tier 1 — insured tree value** (RMA Florida Fruit Tree / RMA Pecan Tree): citrus, avocado, mango, carambola,
    lime, lemon, pecan. *Caveat:* the FFT per-tree stage prices are **WAIB-only** (dynamic), so only citrus is
    fully filled from a static source so far.
  - **Tier 2 — UF/IFAS replacement/establishment cost** (FE-series budgets): blueberry, sugarcane, forage,
    peach, guava, lychee, longan, mamey, banana, passion fruit, nursery, etc.
  - **Neither → MISSING** (grapes, pongamia, dragonfruit, persimmon, macadamia, caimito… all < 150 ac except
    pongamia ~900 ac & grapes ~277 ac). No proxy default.

### Insurance / replacement coverage matrix
| Crop | Numerator source | Denominator source | Tier |
|---|---|---|---|
| Citrus | RMA FFT tree value | RMA fruit reference | 1 (done) |
| **Avocado** | RMA FFT tree value ($64/$150/$187) | UF/IFAS FE837 $5,122/ac | **1 (done → fix [0.56,0.79])** |
| Mango / Carambola / Lime / Lemon | RMA FFT tree value *(AIB lookup)* | crop insurance / UF/IFAS | 1 (numerator pending) |
| Pecan | RMA Pecan Tree value | Pecan Revenue | 1 |
| Blueberry | UF/IFAS establishment (no bush program) | RMA Highbush price election | 2 (done) |
| Sugarcane | UF/IFAS/LSU establishment | NASS crop value | 2 (done, P) |
| Forage | UF/IFAS establishment | NASS hay / PRF CBV (M) | 2 (done) |
| Peach / Guava / Lychee / Longan / Mamey / Banana / Passion fruit | UF/IFAS budget | crop insurance / UF/IFAS | 2 (to do) |
| Nursery | EPLPPS (plant = whole inventory) | — (f≈1) | special |
| Grapes / Pongamia / Dragonfruit / Persimmon / Macadamia / Caimito | none | none | MISSING (< 150 ac each) |

---

## Per-crop detail (parameter → value → source → status)

### Citrus  (profile 1)
| Parameter | Value | Source | St |
|---|---|---|---|
| trees/acre (density) | 145 (25×12 ft, state avg) | UF/IFAS FE1050 | G |
| fruit (crop) value | ~$1,775/ac (2025, Polk, 9-yr late orange) | RMA fruit reference / UF/IFAS CG096 | G |
| mature tree value (→ ceiling) | RMA stage-III $87/tree (2019), $100 (2025) | RMA FL Fruit Tree Handbook; CG096 | G |
| young/just-planted tree value (→ floor) | RMA stage-I ~$25/tree; UF/IFAS reset ~$36–38/tree | RMA FFT Handbook; UF/IFAS FE915/FE995 | G |
| **fix_ceiling** | **0.88** = 87×145 / (87×145 + 1,775) | derived from above | G |
| **fix_floor** | **0.67** = 25×145 / (25×145 + 1,775) (reset $38 → 0.76) | derived from above | G |
| years to full bearing | ~10 | UF/IFAS FRED grove model | G |
| productive lifespan / decline | pre-HLB ~30–50; post-HLB uncertain | UF/IFAS FE983 (HLB) | P/M |

### Blueberries (southern highbush, profile 1)
| Parameter | Value | Source | St |
|---|---|---|---|
| plants/acre | 1,936 (2.5×9 ft) | UF/IFAS FE1002 Table 4 | G |
| just-planted value (→ floor) | plants + planting labor **$4,840/ac** | FE1002 | G |
| mature established-bush value (→ ceiling) | cumulative establishment **EX-INFRA $36,708/ac** (= $56,306 total − $19,598 infra) | FE1002 | G |
| infrastructure EXCLUDED | $19,598/ac (machinery $5,488 + irrigation $14,110) | FE1002 | G |
| crop value (denominator) — **INSURANCE basis** | **~$18,900/ac** = RMA Highbush price election $2.70/lb (2020) × APH 7,000 lb/ac | RMA price election (Farm Credit CFL, reporting RMA-set); FE1002 yield | G |
| ~~old crop value (gross revenue)~~ | ~~$22,200–$39,200/ac~~ (superseded) | FE1002 Tables 10–12 | — |
| **fix_floor** | **0.20** = 4,840 / (4,840 + 18,900) | derived (insurance denom) | G |
| **fix_ceiling** | **0.66** = 36,708 / (36,708 + 18,900) | derived (insurance denom) | G |
| years to full production | 4 (production yr 3–4) | FE1002 | G |
| plateau end / decline | yr 7; −3%/yr after yr 7 | FE1002 / MG359 | G |
| productive lifespan | 8–10 | FE1002 | G |

**Basis note (was G\*, now G):** blueberry now uses an **RMA-insurance crop value** (price election × APH),
the **same denominator basis as citrus** (RMA fruit reference). This makes the two fix values cross-comparable.
Numerator is UF/IFAS establishment cost (no RMA bush tree-value program exists) — consistent with the
**tier-2** rule below. **Vintage caveat:** price election is 2020, APH yield 2015; the current-year Highbush
election lives only in the RMA WAIB (not a static citable figure). The **RMA fact-sheet $0.81/lb is Rabbiteye**,
not the Highbush election — do not use it.

### Sugarcane (profile 2, ratoon-declining)
| Parameter | Value | Source | St |
|---|---|---|---|
| crop cycle | 1 plant cane + ~2 ratoons (to 3–4) before replant | UF/IFAS PI207; SS-AGR-232 | G |
| crop value — **INSURANCE basis** (updated 2026-07-20) | **~$1,850/ac** = RMA APH Established Price $0.2020/lb sugar × sucrose factor 0.1090 × 42 t/ac × 2000 | RMA AIB: Sugarcane (0038), FL Palm Beach, CY2025, Plan APH 90 | G |
| ~~crop value (NASS gross)~~ | ~~$2,580/ac~~ (superseded — replaced by insurance basis for consistency) | NASS 2023 | — |
| plant-cane establishment — FL (archival) | **~$622/ac** = land prep $293 + plant cane $329 (2008–09) | UF/IFAS SC088 (ARCHIVAL, no newer FL budget) | P |
| plant-cane establishment — LA proxy (current) | **$900–$1,260/ac** (hand $900 / machine $963 / billet $1,260) | LSU AgCenter Staff Report 2025-38 (Jun 2025) | P (proxy) |
| **fix_floor** | **0.25** = 622 / (622 + 1,850) (FL archival) | derived (insurance denom) | P |
| **fix_ceiling** | **0.41** = 1,260 / (1,260 + 1,850) (LA billet proxy) | derived (insurance denom) | P |

**Sugarcane — what the 2026-07-20 AIB pull fixed and what it did NOT.** The AIB APH price puts the **denominator**
on an insurance basis (~$1,850/ac), **consistent with citrus/blueberry** (was NASS gross $2,580). But the **weak
part is the numerator** (plant-cane establishment), and that is **NOT fixable via insurance** — cane is not a tree,
so there is no RMA tree-value program; the numerator can only come from a cost budget, and the FL budget (SC088) is
**2008–09 archival** with **no post-2015 replacement**, forcing an LA proxy. So sugarcane **stays P**. The
[0.25, 0.41] band is establishment-cost **source uncertainty** (FL-archival vs LA-proxy), NOT the profile-2
ratoon-age decline (per-ratoon % still **MISSING**). Only a **current Florida plant-cane establishment budget**
would raise this to G — and none has been published.

### OtherFruitTree (LUMPED: avocado, mango, peach, pecan, grapes, tropical…) (profile 1)
| Parameter | Value | Source | St |
|---|---|---|---|
**AVOCADO — tier-1 SOURCED (RMA tree value + UF/IFAS crop value):**
| Parameter | Value | Source | St |
|---|---|---|---|
| avocado trees/ac | 100 | UF/IFAS FE956 | G |
| avocado crop value (denominator) | **$5,122/ac** (16,500 lb × $0.31/lb) | UF/IFAS FE837 | G |
| RMA tree value — Stage I / II / III | **$64 / $150 / $187 per tree** (Reference Max) | RMA AIB: Avocado Trees (0212), FL, Miami-Dade, 2026, Tree Dollar Plan 40 | G |
| **avocado fix_floor** | **0.56** = 64×100 / (64×100 + 5,122) | derived | G |
| **avocado fix_ceiling** | **0.79** = 187×100 / (187×100 + 5,122) | derived | G |

**MANGO — pending (crop value ready, tree value to pull):**
| Parameter | Value | Source | St |
|---|---|---|---|
| mango trees/ac | 80 | UF/IFAS FE1115 | G |
| mango crop value (denominator) | **$7,667/ac** (18,700 lb × $0.41/lb) | UF/IFAS FE1115 | G |
| RMA tree value — Stage I/II/III | **to pull from AIB** (Mango Trees, FL, Miami-Dade, Plan 40) | RMA AIB | M (to fetch) |

**Other species:** peach (bear yr 1–2, life 8–10; UF/IFAS Gardening Solutions); pecan (bear 8–12, life 50–75+;
**separate RMA Pecan Tree value program, FL insurable**; HS229). CTV endorsement values (avocado D02 $50–93,
D03 $74–185) are an optional add-on — NOT used (we take the base Reference Maximum).

**Lumping note:** OtherFruitTree is one coarse CSV row but avocado/mango/peach/pecan have different fix. Avocado
[0.56, 0.79] is now tier-1 clean. To use per-species values the class must be disaggregated (code keys on the
coarse cal_key today); until then the CSV OtherFruitTree row stays MISSING and avocado/mango live here.

### OtherFruitTree species sweep (2026-07-17) — what exists and what does NOT
Searched every nameable OtherFruitTree subclass. **Record this so the search is not repeated.**

**KEY STRUCTURAL FINDING — tier-2 is much thinner than the FRED budget list suggests.** UF/IFAS publishes
"enterprise budgets" for ~20 perennials, but **almost all are OPERATING budgets for already-established
groves**: they contain no nursery-plant price and no establishment cost. FE1127 (lychee) states it outright:
*"We have not considered grove establishment costs…"* Only **avocado (FE956)**, **blueberry (FE1002)**,
**peach (FE1016)** are true establishment budgets, plus partial plant lines in dragonfruit (FE888) and
papaya (FE918). An earlier note in this file claiming broad establishment-budget coverage was **wrong**.

| Species | ac | trees/ac | crop value/ac | plant value (numerator) | fix |
|---|---|---|---|---|---|
| **Pecans** | 703 | 27 (UGA) | ~$1,270 (GA proxy) | **RMA Pecan Tree $117 / $253 / $290** (23-PCT) | **[0.71, 0.86]** P ✅ |
| Peaches | 425 | 156 (FE1016) | ~$12,267 (6,525 lb × $1.88) | floor **$2,390.70/ac** (trees $1,872 + planting $390 + guards $129) | floor 0.16; **ceiling M** (needs FE1016 yr1–3 infra decomposition) |
| Dragonfruit | 141 | 1,743 | $25,650 (FE888, archival 2010) | floor **$3,360/ac** (vines+planting) | floor 0.12; **ceiling M** (cumulative embeds $18,590/ac trellis) |
| Papaya | 10 | 454 | $11,600 / 2-yr cycle (FE918) | floor **$563/ac** (trees $338 + planting $225) | floor 0.09; **ceiling M**; 2-yr crop ≈ near-annual |
| Longan | 178 | 87 (FE1049) | $27,080 | **M** — operating budget only | **M** |
| Lychee | 52 | 75 (FE1127) | $13,388 | **M** — pub excludes establishment | **M** |
| **Carambola** | 80 | 140 (FE1079) | $24,752 | **RMA FFT $99 / $174 / $244** (AIB 2026, Miami-Dade) | **[0.36, 0.58]** ✅ tier-1 |
| Mamey | 6 | 116 (FE1039) | $11,521 | **M** — operating budget only | **M** |
| **Mangos** | 449 | 80 (FE1115) | $7,667 | **RMA FFT $64 / $150 / $187** (AIB 2026, Miami-Dade; same schedule as avocado) | **[0.40, 0.66]** ✅ tier-1 |
| Grapes | 277 | **M** | **M** | **M** — UF/IFAS has NO Florida grape budget (its linked budgets are **North Carolina 2006**) | **M** |
| Blackberries | 55 | **M** (spacing only) | weak (news blog) | **M** — no UF/IFAS budget exists | **M** |
| Pongamia | 900 | **M** | **M** | **M** — no UF/IFAS or USDA budget; only company-origin trade press (Terviva). UF/IFAS Invasive Assessment: **invasive, not recommended** | **M** |
| OtherGroves / TropicalFruit / Berries | 14,617 | — | — | **no species identity** — generic catch-all labels | **M permanently** |
| Persimmon / Caimito / Macadamia | 11 | — | — | not searched (< 10 ac each) | **M** |

**Remaining routes:** (1) AIB pulls for **Mango Trees** and **Carambola Trees** (RMA FFT covers both) → tier-1;
(2) decompose FE1016 years 1–3 to strip infrastructure → peach ceiling. Everything else is genuinely unavailable.

**Floor-basis caveat discovered here:** FE956 gives avocado's *literal just-planted* cost as ~$25/tree
($20 nursery + planting), but **RMA Stage I is $64/tree** — Stage I is the youngest *insurable* class, not a
newly-set tree. So an RMA-Stage-I floor is **systematically higher** than a literal just-planted floor
(avocado fix_floor 0.56 vs 0.33). Citrus has the same tension (RMA stage-I $25 vs UF/IFAS reset $36–38).
Current rows use the **RMA Stage I** convention consistently; revisit if the floor should mean "newly set".

### Forage / pasture / hay / sod (profile 3, standing year-round)
| Parameter | Value | Source | St |
|---|---|---|---|
| bahiagrass pasture establishment | **$402.83/ac** (itemized: prep $79 + planting $157 + fert/weed $113 + labor $54) | UF/IFAS RCREC (Baker, 2024) | G |
| bermudagrass hay establishment | **~$300–350/ac** | UF/IFAS RCREC-Ona | G |
| forage value — extensive (all-hay avg) | **$276/ac** = 2.3 t/ac × $120/t | USDA NASS FL 2025 | G |
| forage value — intensive hay | **~$1,300/ac** = 6–8 t/ac × ~$200/t | UF/IFAS Ona "Horse Hay" | G |
| PRF County Base Value ($/ac) | **MISSING** — Florida grazing/hay CBV only in RMA PRF DST (interactive, not citable) | RMA PRF | M |
| **fix_floor** (intensive hay) | **0.20** = 325 / (325 + 1,300) | derived | G |
| **fix_ceiling** (extensive pasture) | **0.59** = 402.83 / (402.83 + 276) | derived | G |

**Forage note:** profile 3 (no age ramp), so the [0.20, 0.59] band is **management intensity**, not age —
intensive irrigated hay (high value → low fix) vs extensive grazing pasture (low value → high fix). Florida's
4.7M forage acres are **dominated by grazing pasture**, so the operative value is the **upper end (~0.59)**.

**DEFERRED (2026-07-20).** Forage is **not** improvable by more sourcing: there is no single true fix per parcel —
the band is the real spread of management intensity, and we cannot know each parcel's intensity. Unlike sugarcane
(fixable with a current FL budget), forage's uncertainty is structural. **Leave the interval; calibrate against
USDA post-event loss data** rather than hunting for a better number. Do not re-source. (Matters most because
forage is 83% of standing acreage and thus dominates model output — so the calibration step is the priority.)

### Nursery / greenhouse (continuous) — 73,942 ac across 21 subclasses
| Parameter | Value | Source | St |
|---|---|---|---|
| seasonal crop value (denominator term) | **0 by definition** — the plant IS the product; nothing is harvested off a retained plant | structural | S |
| **fix_floor = fix_ceiling** | **1.0** = plant / (plant + 0) → **v = 1 year-round** | structural | S |
| age error bar | **collapses** — inventory holds all plant sizes at once, so there is no single age | structural | S |
| absolute $/ac (not needed for the fraction) | RMA Nursery Value Select / EPLPPS plant price schedule | RMA NVS | (not pulled) |

**Why f=1 (status S = structural, NOT an estimate and NOT sourced data).** For a fruit tree the tree is a
*retained asset* and the fruit is the *seasonal crop* — two things, so fix < 1. For a nursery **the plant is the
product**: there is no seasonal harvest off a permanent plant, so the seasonal term in the denominator is zero
by definition and fix = 1. This is a definitional consequence, so filling it does **not** violate the
"don't estimate — mark MISSING" rule; it is a different category from un-sourced data.

**Reading v = 1 correctly:** it means **all value is EXPOSED year-round**, *not* that loss is 100%. The damage
fraction comes from the hazard. Contrast: fallow off-season v = 0 (nothing to lose); citrus off-season
v = 0.67–0.88 (trees exposed, fruit gone); a nursery is **never empty** — full sellable inventory always standing.

---

## Source links
- RMA FL Fruit Tree Insurance Standards Handbook — https://www.rma.usda.gov/sites/default/files/handbooks/2021-24110-Florida-Fruit-Tree-Insurance-Standards.pdf
- RMA FL Citrus Fruit fact sheet — https://www.rma.usda.gov/en/Fact-Sheets/Valdosta-Regional-Office-Fact-Sheets/Citrus-Fruit-2019-FL
- RMA Tree-Based Dollar Plan — https://www.rma.usda.gov/taxonomy/term/255
- USDA FSA Tree Assistance Program (TAP) — https://www.fsa.usda.gov/resources/programs/tree-assistance-program-tap
- UF/IFAS CG096 (citrus crop insurance) — https://ask.ifas.ufl.edu/publication/CG096
- UF/IFAS FE1050 (new grove economics, density) — https://edis.ifas.ufl.edu/publication/fe1050
- UF/IFAS FE995 / FE915 (citrus reset cost per tree) — https://edis.ifas.ufl.edu/publication/FE995
- UF/IFAS FE983 (citrus HLB) — https://ask.ifas.ufl.edu/publication/FE983
- UF/IFAS FE1002 (blueberry enterprise budget) — https://ask.ifas.ufl.edu/publication/FE1002
- UF/IFAS PI207 (sugarcane crop/pest profile) — https://edis.ifas.ufl.edu/pi207
- UF/IFAS SS-AGR-232 (sugarcane overview) — https://ask.ifas.ufl.edu/publication/AG232
- UF/IFAS FE956 (avocado establishment) — https://ask.ifas.ufl.edu/publication/FE956
- UF/IFAS HS229 (pecan) — https://ask.ifas.ufl.edu/publication/HS229
- UF/IFAS RCREC-Ona (bahiagrass establishment/economics) — https://rcrec-ona.ifas.ufl.edu/
- UF/IFAS RCREC bahiagrass establishment budget (Baker 2024, $402.83/ac) — https://rcrec-ona.ifas.ufl.edu/media/rcrec-onaifasufledu/pdf/2024-04-22-CFLAG-Pasture-Mangement-School---Establishing-Bahiagrass.pdf
- UF/IFAS Ona "Horse Hay: A Cash Crop" (hay yield/price) — https://rcrec-ona.ifas.ufl.edu/news-and-publications/in-focus-archives/forage/horse-hay-cash-crop-for-florida-cattlemen/
- USDA NASS Florida State Ag Overview (hay 2.3 t/ac × $120/t; sugarcane $61.30/ton) — https://www.nass.usda.gov/Quick_Stats/Ag_Overview/stateOverview.php?state=FLORIDA
- USDA NASS Crop Values 2024 Summary — https://www.nass.usda.gov/Publications/Todays_Reports/reports/cpvl0225.pdf
- UF/IFAS FE837 (avocado costs/profitability, crop $5,122/ac) — https://ask.ifas.ufl.edu/publication/FE837
- UF/IFAS FE1115 (mango profitability, 80 trees/ac, crop $7,667/ac) — https://ask.ifas.ufl.edu/publication/FE1115
- UF/IFAS SC088 (sugarcane muck-soil costs 2008–09, ARCHIVAL) — https://journals.flvc.org/edis/article/view/118490
- LSU AgCenter Staff Report 2025-38 (LA sugarcane planting cost proxy) — https://www.lsuagcenter.com/topics/crops/sugarcane/economics/budget
- RMA Florida Fruit Tree Fact Sheet (per-tree prices are WAIB-only) — https://www.rma.usda.gov/sites/default/files/2024-02/Florida-Fruit-Tree-Fact-Sheet.pdf
- RMA Pecan Tree fact sheet (FL insurable) — https://www.rma.usda.gov/about-crop-insurance/fact-sheets/pecan-tree
- RMA Blueberries fact sheet (Highbush vs Rabbiteye) — https://www.rma.usda.gov/sites/default/files/2024-10/Blueberries.pdf
- RMA Web Actuarial Information Browser (WAIB — dynamic price elections / FFT tree prices) — https://webapp.rma.usda.gov/apps/ActuarialInformationBrowser/

## Honesty note
Agronomic facts (maturity, lifespan, decline, establishment cost) are UF/IFAS/RMA-cited. The **fix→loss mapping
and the profile framework are a modeling structure, NOT a validated loss relationship** → to be **calibrated
against USDA loss**. Sugarcane fix is P (archival FL / LA-proxy establishment). Blueberry and forage fix inputs
are now grounded (insurance / UF/IFAS-cited), but the fix→loss mapping itself still needs USDA-loss calibration.
