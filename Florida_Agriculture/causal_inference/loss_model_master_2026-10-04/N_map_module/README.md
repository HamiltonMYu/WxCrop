# N. Map module: pluggable overlay layer of the county × month censored RMA model (2026-10-04)

Interface correction of 2026-10-09: the current live run is already `censored_rma_v6`. The native `type=month` control is shown by the browser in the user's regional format, which gives a Chinese-locale label of the form "2024 year 10 month". It is now a fixed `YYYY-MM` text, and the control has moved into the default-collapsed "Research preview · county insurance-payout model". The selected month is the RMA loss month and is independent of the daily date above the map. This is a county-level insurance-payout model with no per-parcel loss results. The county legend, hover notes and summary now state this basis explicitly. The initial v5 integration record of 2026-10-04 is kept below.

**Live (preview level)**: the "Reviewed loss results" toolbar of the Crop Viewer gains a "Model month" month input and a "Load county model (RMA-scale)" button. The button loads the county-level results of that month from the `censored_rma_v5` run and shows them with the existing county-level loss overlay. The existing statewide Milton map, the Citrus v4 preview, and JSON import/export are all unchanged.

## Data
`build_saved_run.py --model E2_day --pred ../C_censored_rma/pilot_v5/predictions_v5.csv.gz --run censored_rma_v5` → `runs/censored_rma_v5/index.json` + 250 `county_loss_YYYY-MM.json` (2004-01 … 2024-12).
Each county record holds: insurance-equivalent expected payment (central, with lower/upper as d±1.28σ mixed through the deductible, an operational range and not a calibrated interval), insurance-basis loss rate, production-basis loss rate = insurance basis / κ (1.65, interval 1.36–2.00), the production-basis dollars for citrus (using the county-level on-tree value from A), observed RMA weather-type payments of that month, whether it is a storm month, and the maximum wind exposure.
**All are leave-one-year-out predictions**: the model never saw that calendar year.

## Additions to existing files (reversible)
- `Agents/Geospatial_Loss_Reporting_Agent.py` gets `list_censored_rma_runs` and `load_censored_rma_month` appended at the end (comments mark the block boundaries).
- `api.py`: `/v1/crop/saved-loss-map` gets a `month` parameter and routes requests whose `run` starts with `censored_rma` to the new loader. A new `/v1/crop/saved-loss-runs` is added.
- `web/index.html`: one `<input type="month" id="crop-loss-model-month">` and one button `#crop-loss-model`.
- `web/crop.js`: one click handler, reusing `applyStatewideLossMap`.
Removing the module means deleting the four additions above and this directory. The container bind-mounts the repository, and `docker restart nasa-graph-agent` was run once to make the API take effect. Web files are served directly by nginx.

## Verification
- `GET /api/v1/crop/saved-loss-map?run=censored_rma_v5&month=2022-09` → 42 counties, central $190.7M, observed $200.7M.
- 2024-10: central $93.0M, observed $123.3M. DeSoto insurance-basis d 0.60, production-basis 0.36, citrus production-basis loss $10.6M.
- The page and scripts return the new control through nginx.

## Basis labeling (shown in the page status bar)
"Insurance-equivalent expected indemnity … leave-one-year-out … production-scale fraction = insurance-scale / κ". It is not observed loss, not the UF/IFAS screening map, and limited to Florida.

## Known limits
- County-level monthly, with no parcel detail (parcel_detail_mode = none).
- Non-citrus crops have no production-basis dollars (no county-level V), only production-basis loss rates.
- Months after 2025 have no results: insurance data and the weather panel end at 2024-12.
- Vegetables in the Irma month are still over-predicted by a factor of 5 (see pilot_v5).

## Addendum (same day): consistency check against UF/IFAS county reports (`uf_report_consistency.csv`)
UF county-level estimates are not ground truth, but they are the only external source with dollars by county. County-level Spearman between the insurance-equivalent basis and UF: Ian 0.68, Idalia 0.73, Helene 0.77, Irma 0.60, Milton 0.33. The Spearman of observed RMA itself with UF is also only 0.37–0.82, so 0.3–0.8 is already close to the upper limit set by the labels themselves.
In scale, UF is 3–25 times larger than the insurance-equivalent basis (Irma $1.23 billion vs $48 million). The gated production-basis dollars agree with the UF total over the same counties in Milton ($205 million vs $204 million) and are $220 million vs $620 million for Ian. But the county-level ranking of the production basis is weak (Milton 0.03), because after gating only a few counties remain and sugarcane dominates.
Result: on the map the **insurance-equivalent basis is the rankable, interpretable main output**. Production-basis dollars serve only as a magnitude reference, and the page labels insured_share and the reasons for null values by group.

## Addendum (same day): binned mapping test (`uf_bin_agreement.csv`)
Question: the amount conversion failed, but if losses become tiers, can the percentages map correctly? The reference is 183 county events in 7 UF/IFAS storms.
**Relative quartiles within an event** (no scale needed): insurance-equivalent dollars → exact hit 0.45 (random 0.25), within one adjacent tier 0.87 (random 0.625), quadratic weighted kappa 0.58. The top UF tier counties are recovered by the top model tier at 65%, and 92% of the top model tier falls in the top two UF tiers. The kappa of observed RMA itself against UF is only 0.50, so the model is somewhat smoother than the labels. The loss rate d alone (not multiplied by liability) has kappa 0.48, worse than the dollars multiplied by liability.
**Absolute dollar tiers** (<$1M, 1–5M, 5–20M, >20M), with the scale set by a leave-one-event-out global coefficient (the median of UF / insurance-equivalent dollars, 20–30 times in each event): exact hit 0.41, within one adjacent tier 0.88, kappa 0.47. Relative tiers are slightly better than absolute tiers, but both are far above random, which shows that the gap is mainly scale and that tiers get around most of the scale problem.
