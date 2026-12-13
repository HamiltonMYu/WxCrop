# crop_value_age.csv — perennial value-age parameters (for the vulnerability / loss error bar)

Per-crop parameters for the crop **vulnerability index** used in loss estimation. Only for
perennial / semi-perennial / continuous crops (annuals use the simple planting→harvest ramp).

## Conventions (important)
- **`MISSING`** = data we do NOT have and did **not** estimate — needs sourcing before use.
- **`N/A`** = structurally not applicable (e.g., a continuous crop has no "years to maturity").
- **A range like `8-10` or `8-80+`** is a documented UF/IFAS span, **not** a guess. For lumped
  classes (OtherFruitTree) the range is intentionally wide — that IS the uncertainty.

## Columns
| Column | Meaning | Source? |
|---|---|---|
| `cal_key` / `class` / `lifecycle` | crop identity (matches crop_lifecycle.csv) | data |
| `value_age_profile` | 1 = establish→peak→decline; 2 = ratoon-declining (sugarcane); 3 = quick-establish→plateau (forage); `continuous` | UF/IFAS-informed |
| `years_to_maturity_yr` | age at full production | **UF/IFAS** |
| `plateau_end_yr` | age when decline/senescence begins (t_decline) | **UF/IFAS where known, else MISSING** |
| `productive_lifespan_yr` | productive life before replacement | **UF/IFAS** |
| `post_peak_decline` | value/yield decline after plateau | **UF/IFAS where known** |
| `fix_floor` | fixed-asset fraction at **just-planted** age = young-tree/(young-tree+crop). **Lower** bound of the age error bar. Citrus **0.67**; others `MISSING` | derived |
| `fix_ceiling` | fixed-asset fraction at **mature** age = mature-tree/(mature-tree+crop). **Upper** bound. Citrus **0.88**; others `MISSING` | derived |
| `floor_source` | how **fix_floor** was derived + its source (numerator plant value ÷ denominator crop value, formula, status) | — |
| `ceiling_source` | how **fix_ceiling** was derived + its source. **If the source is the SAME as floor** (e.g. same AIB pull / same publication, just a different tree stage), the cell starts with **`Same as floor`** and notes only the ceiling-specific value. **If the ceiling comes from a DIFFERENT source**, it starts with **`DIFFERENT SOURCE:`** and is spelled out in full (e.g. Sugarcane floor=UF/IFAS SC088 archival vs ceiling=LSU LA proxy; Forage floor=intensive bermuda hay vs ceiling=extensive bahia pasture). | — |
| `source` | UF/IFAS publication(s) for the age/lifespan fields | — |
| `notes` | caveats | — |

## How it feeds the error bar (per-parcel age is UNKNOWN by design)
For a crop at date t, seasonal progress `s(t) ∈ [0,1]`:
- annual: `v = s(t)` (0 off-season).
- perennial: `v = f·a(age) + (1−f)·s(t)`, with `a(age)` the value-age factor (profile 1/2/3).
Because parcel age is unknown, compute the **range over the productive life**:
`v_min = f·a_min + (1−f)·s(t)` … `v_max = f·1 + (1−f)·s(t)` → **loss ∈ [v_min, v_max] · value**.
This one interval absorbs three uncertainties: (i) unknown age, (ii) species lumping (OtherFruitTree),
(iii) HLB-disrupted citrus economic life.

## Still MISSING (to source or calibrate before the model is usable)
- `model_floor_f`, `model_a_min`, `model_a_end` for **every** crop → calibrate vs USDA loss.
- Citrus: `plateau_end_yr`, post-HLB `productive_lifespan`, `post_peak_decline`.
- Sugarcane: per-ratoon decline %.
- OtherFruitTree: mango bearing age / lifespan; per-species split if the class is disaggregated.
- Forage: specific `productive_lifespan` figures.

## Floor `f` — definition & per-plant grouping (decided 2026-07-16)
**Definition:** fixed-asset fraction `f` = **plant-replacement value ONLY** ÷ (plant-replacement + seasonal crop value).
**Infrastructure (irrigation, beds, machinery) is EXCLUDED** — varies per farm, separate loss line.

**Fix value is an ERROR BAR, not a single floor:** a plant's replacement value rises with age, so
`fix ∈ [fix_floor (just-planted), fix_ceiling (mature)]`. Per-parcel tree age is unknown, so vulnerability is
reported as the interval `[v(fix_floor), v(fix_ceiling)]`. RMA's **mature** tree price = the **ceiling**; the
**young/reset** tree price = the **floor**. (Citrus: RMA stage-I ~$25 & UF/IFAS reset ~$38/tree → fix_floor 0.67;
RMA stage-III $87–100/tree → fix_ceiling 0.88; ÷145 trees/ac, vs fruit ~$1,775/ac.)

**Scope:** 70 of 280 non-fallow subclasses are standing plants that need a floor (192 annuals → f=0). They
collapse to ~6–8 plant groups; acreage is dominated by three (forage/sugarcane/citrus ≈ 93%):

| Group (profile) | subclasses | acres | floor |
|---|---|---|---|
| Forage / grass (3) — pastures, hay, sod, rangeland | ~25 | ~4.7M (78%) | 1 value |
| Sugarcane (2) | 1 | 569k | 1 |
| Citrus (1) — incl. lemons/satsuma | 3 | 370k | ✅ 0.85 |
| Nursery / ornamental (continuous) | ~20 | ~74k | 1 (inventory concept) |
| Fruit/nut trees non-citrus (1) — blueberry, avocado, mango, peach, pecan, grapes, tropical | ~20 | ~28k | source blueberry/avocado; long tail = shared default or MISSING |

Sourcing ~6–8 group floors covers >99% of standing acreage.

## Species rows — disaggregating a lumped class (added 2026-07-17)
A row's `cal_key` column may hold **either** a coarse class (`OtherFruitTree`) **or** a fine `Crop` subclass
(`Avocados`, matching `crop_lifecycle.csv`'s `Crop` column and the parcel's `Crop` property).

**Lookup order (client):** species row (`p.Crop`) → falls back to the lumped row (`p.cal_key`). Calendars are
**not** affected — `seasonalProgress` stays keyed on `cal_key`. The popup tags a species hit with
`[species: …]` so it is visible which row was used.

This lets a lumped class carry per-species values without forcing one wrong number on the whole class: e.g.
`Avocados` (9,705 ac — the largest OtherFruitTree species) uses its own tier-1 fix [0.56, 0.79], while the
`OtherFruitTree` row stays MISSING so mango/peach/pecan/grapes honestly show "(missing parameters)" until each
is sourced. Backend needs no change — `get_value_age()` keys the dict on whatever is in the `cal_key` column.

## Sourcing hierarchy (decided 2026-07-17) — no fabricated long-tail fallback
Fill `fix_floor`/`fix_ceiling` in this order (full matrix + citations in `SOURCES.md`):
- **Denominator (crop value):** RMA-insurance crop value (price election × APH / reference) where it exists —
  uniform basis; else NASS value / UF/IFAS gross revenue.
- **Numerator (plant value):** **Tier 1** = RMA insured tree value (Florida Fruit Tree / Pecan Tree: citrus,
  avocado, mango, carambola, lime, lemon, pecan). **Tier 2** = UF/IFAS establishment/replacement cost (blueberry,
  sugarcane, forage, peach, guava, lychee, …). **Neither → MISSING** (no proxy default).
- The **long tail** (grapes, pongamia, dragonfruit, persimmon, macadamia, caimito… all < 150 ac except pongamia
  ~900 ac & grapes ~277 ac) **stays MISSING** and shows "(missing parameters)" on the map — it does not move any
  aggregate, so it is not worth a fabricated proxy.

**Filled so far (2026-07-17):** Citrus [0.67, 0.88] G · Blueberry [0.20, 0.66] G (insurance basis) ·
Forage [0.20, 0.59] G (mgmt-intensity band) · Sugarcane [0.19, 0.33] P (archival FL + LA proxy).
OtherFruitTree: denominators sourced (avocado $5,122/ac, mango $7,667/ac), numerator pending. Nursery: f≈1 concept.

**Caveat — FFT tree prices are WAIB-only:** RMA Florida Fruit Tree per-tree stage prices for avocado/mango are
NOT in any static handbook; they live only in the RMA Actuarial Information Browser (dynamic). So tier-1 for the
non-citrus trees needs an interactive WAIB lookup before it can be filled.
