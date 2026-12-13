# Satellite tree-age dating — feasibility record (2026-07-22/23)

## Current production interpretation (corrected 2026-08-02)

The live layer is an **evidence/status screening layer**, not a validated parcel tree-age census.
The old `mature_pre1985 => >=41 yr` rule was withdrawn because its A input is the median of a
1985–1993 epoch, not a 1985 observation. Its 4,910 records now use
`green_epoch_1985_1993`, have `age_min=null`, and say that establishment year is unknown.

Canonical outputs also separate `age_kind`, `standing_status`, `observation_window`, and heuristic
`confidence`. CDL modal non-woody labels are inconclusive unless repeated high parcel coverage is
available. NAIP/NIR structure checks require recent and repeated evidence instead of a maximum from
any single year. Confidence is not calibrated accuracy; absent an independent holdout, low/medium
describes evidence strength only. See `age_schema.py` and `data_manifest.json`.

**Goal.** Collapse the per-parcel **fix error bar** (`[fix_floor, fix_ceiling]`, wide because per-parcel
tree AGE is unknown) into a point estimate by dating each perennial parcel's planting/establishment from
satellite time series — **with calibrated uncertainty and honest abstention** where it can't be dated.

## Scope — only ~8,000 parcels need this
Of 171,135 FSAID parcels, **only 8,079 (4.7%)** are profile-1 woody trees where age matters
(Citrus 5,677 + Fruit Non-citrus 2,402). The rest are irrelevant to age: annuals (f=0), forage
(profile-3, fix constant), nursery (f=1), sugarcane (profile-2 ratoon). **Never hand-inspect 171k.**

## What was validated
1. **Data/compute access.** Google Earth Engine set up on a service account (see `/home/SERVER_STATUS.md`;
   client in `~/ee-venv`, key in `~/.config/ee-key.json`). Also proved the no-auth path works:
   Microsoft Planetary Computer STAC + rasterio (used for the first probe).
2. **Extraction method (settled).** **Parcel-MEAN** annual NDVI, harmonized **Landsat 5/7/8/9** (1985–2025,
   41 yr), growing-season (Apr–Nov) **median composite**, cloud-masked via QA_PIXEL, at 30 m.
   - The first probe used a **single point** → unusable sawtooth (Avocado swung 0.1↔0.9).
   - Switching to **parcel-mean via GEE `reduceRegions`** removed the noise and revealed clean trajectories.
     `_gee_ndvi.py` → `ndvi_gee.png`; trajectories cached in `ndvi_traj.json`.
3. **Signal is real** (3-parcel feasibility, `ndvi_gee.png`):
   - **Avocado**: low ~0.3 (1985–2012) → **ramp 2013–2019 to ~0.55** → plateau = an establishment/intensification ramp.
   - **Citrus**: rise to ~0.6 by 2003 → **HLB decline 2005–2019** (trough 0.38) → **recovery 2020–2025** (0.74).
     Corroborated by USGS field verification: this parcel was **Citrus + irrigated in 2017** (not cleared) →
     the dip is decline-in-place, not replant.
   - **Pongamia**: high ~0.65 throughout (planted into former pasture — **no bare baseline**) + 2017–2019 conversion dip.

## Detector prototype and its 3 failure modes (`_detect.py` → `ndvi_events.png`)
A trend/change-point detector (3-yr median smooth → sustained low-regime → regime-location logic) was built.
It **exposed the real difficulties** — this is the finding, not a finished tool:
1. **Climate anomalies fake a baseline.** The Dec-1989 statewide FL freeze (single-year NDVI crash) was first
   mislabeled as a Pongamia "planting ~1989". Fix: require the low regime to be **sustained ≥2 yr**.
2. **Recovery ≠ establishment.** Citrus's 2020+ rehab rise was first mislabeled as "planting ~2017". Fix:
   check for a **prior high plateau** before the low → mid-record decline+recovery, not a young start.
3. **Threshold sensitivity.** After fixes, Pongamia correctly **ABSTAINS** and Citrus is correctly **not**
   establishment — but Avocado flips between "establishment ~2013" and "recent decline" on a ~33% boundary.

**Conclusion:** the clean signal exists, but translating it into establishment/decline/recovery is
**threshold-sensitive and error-prone**. Hand-tuning thresholds on 3 examples would be overfitting. The value
of the detector is that it **can abstain honestly** and **can be calibrated** — not its current raw accuracy.

## The reliability payoff (why this fits the thesis)
The output per parcel is an **age/planting estimate + uncertainty + an abstention flag** (undatable when:
planted into vegetation / mature the whole archive / HLB-confounded), rather than forcing a number on every
parcel. Accuracy and abstention rate are **measured against ground truth**, not asserted.

## Next step — calibration, not more tuning (see labeling plan)
Build a **labeled ground-truth SAMPLE** (a few hundred parcels, NOT all 8k) of true establishment/removal
years, then calibrate thresholds and **report ±N-yr accuracy + abstention rate**. Label sources, in order of
cost: NAIP filmstrip (1 m, biennial 2004+, no-auth, statewide) → USGS/FSAID sparse categorical anchors →
grower survey / county appraiser for a gold subset.

## End-to-end PILOT validation (n=12, 2026-07-23)
Ran the full loop on 12 stratified parcels (5 Citrus, 4 Avocado, 2 Mango, 1 Peach; mixed county/size):
GEE trajectory (`_run_traj.py`→`traj12.json`) → detector (`_predict.py`→`pred12.json`) → NAIP contact
sheets (`_naip_sheet.py`) → **visual ground-truth labels** (`labels_pilot.csv`) → metrics (`_evaluate.py`).

**Ground truth (from NAIP).** 6/12 parcels had a **NAIP-datable establishment** (clear bare→orchard ~2006–2009)
— *all Miami-Dade / Palm Beach tropical fruit* (avocado/mango) planted on rock-plowed bare ground. The 5 citrus
+ 1 peach were **mature by 2005** (establishment predates NAIP; one HLB decline, one removal ~2018).

**Measured results:**
| metric | value |
|---|---|
| Establishment **recall** (datable set) | **1/6 = 17%** — detector missed 5 of 6 real plantings |
| Establishment-year error (the 1 hit) | −3 yr |
| **False** post-2005 establishment claims | **0** (never faked a planting on mature citrus) |
| Decline/removal flagged | 4/5 (but timing unreliable — peach removal ~2018 mislabeled 2003–08) |

**Diagnosis (the actionable finding).** The measurement *infrastructure* works (extraction + NAIP ground truth +
metrics loop all run). But the **detector primitive is wrong**: it keys on a *sustained LOW NDVI baseline*, which
never occurs for the dominant datable case — Miami-Dade tropical fruit on **rock-plowed oolitic limestone**, whose
"bare" NDVI stays moderate, and which establishes canopy fast. So the detector **over-abstains** exactly where
NAIP can see a clear planting. It is safely conservative (0 false positives) but has ~17% recall.

**Fix direction (next iteration):** replace "absolute low-NDVI floor" with a **baseline-agnostic rising-ramp /
trend detector** (Theil-Sen slope over a moving window, or BFAST-style trend break) that fires on the *rate of
increase* regardless of the absolute floor; and/or add **NAIP texture / SAR structure** to confirm bare→canopy.
Also stratify validation: **NAIP validates post-2005 plantings** (tropical fruit); **citrus establishment is
pre-NAIP** and needs Landsat-era visual or historical FSAID layers instead.

## Detector iteration v2/v3/v4 + the deeper finding (2026-07-23)
Tried three establishment primitives on the same 12 parcels:
- **v2** — sustained *low NDVI baseline* (`_predict.py`).
- **v3** — baseline-agnostic *rising ramp* + prior-plateau discriminator (`_predict_v3.py`).
- **v4** — *perennial-canopy stability* (high mean + low interannual variance) (`_predict_v4.py`).

**All three plateaued at ~17% establishment recall (1/6).** Inspecting the raw trajectories
(`traj12.json`) shows **why — the signal genuinely isn't in the 30 m NDVI** for the datable set:
- `ALG_140247`: NDVI **high 0.65–0.80 the whole 1985–2020**, only the 2021 clearing shows — establishment
  invisible (was row crop before, always green).
- `ALG_787492019`: pre-planting is **high-variance** (0.24–0.71, annual row crop) → stable after; the transition
  is a **variance drop, not a level ramp**.
- `ALG_141208`: pre-planting already 0.5–0.6; the "bare 2005" is only a 0.51→0.41 blip (30 m mean dilutes bare
  rock with surrounding veg).
- `ALG_140078` (the one detectable case): had a **genuine 1999–2004 low (0.23–0.35)** → rise; that's why it fires.

**Definitive scoping result.** NDVI-trajectory dating is **bounded by pre-planting land cover**. It reliably sees:
(a) planting **preceded by a real bare/fallow gap** (e.g. HLB-cleared citrus replant, new grove on cleared land),
and (b) **decline / removal / HLB** events. It **cannot** date a direct **row-crop → orchard conversion** (no bare
gap; only a texture/variance change) — the majority of Miami-Dade tropical-fruit plantings. No 1-D NDVI detector
(level/slope/stability) fixes this because the information isn't present at 30 m.

**Revised architecture (the real conclusion):** a **hybrid** —
1. **NAIP 1 m (visual/texture, biennial)** is the workhorse for establishment *presence + year* (it cleanly dated
   all 6, incl. the conversions); automatable via texture/CNN later.
2. **Landsat NDVI (annual)** provides annual-resolution **decline/removal/HLB** detection + refinement where a
   bare gap exists.
3. **Honest abstention** wherever neither applies (mature-through-archive, conversion-without-gap).
This matches the reliability thesis: date what is datable, measure the rate, and abstain on the rest.

## Files in this folder
- `_gee_ndvi.py` — GEE parcel-mean annual NDVI (harmonized Landsat) → `ndvi_gee.png`, `ndvi_traj.json`
- `_detect.py` — prototype trend/change-point detector → `ndvi_events.png`
- `_ndvi_probe.py` — DEPRECATED first probe (single-point via Planetary Computer) → `ndvi_test.png` (kept for contrast)
- `_probe_parcels.geojson` — the 3 test parcels (Pongamia/Citrus/Avocado polygons)
- Production scripts resolve inputs and outputs relative to their own directory; machine-specific absolute paths were removed on 2026-08-02.
