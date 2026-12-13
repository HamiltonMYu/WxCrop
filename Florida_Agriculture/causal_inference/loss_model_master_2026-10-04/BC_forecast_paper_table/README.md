# Sources of the numbers in the paper's forecast table

Every cell of the paper's Supplementary Table 4 (Crop-Agent `supplementary.tex`, since 2026-11-23, previously 3, and cited from Data preparation in the Methods, "Forecast inputs of each hazard and their check against observed inputs") is read by `build_table.py` from the result files of the three forecast tests. Nothing is recomputed.

- Hurricane: `../AT_nhc_forecast_test/eval_dayahead.json` (`sources.primary_day_1/2/3`, lead time counted to the target day, in use since 2026-11-18, see the v3 section of that directory's README). The "reanalysis gust only" row is still read from `era5_only` in `eval_daily_v2.json` (all 98 storms, independent of lead time). The county ranking is the median per-storm Spearman correlation over storms where any source reaches H≥1.
- Freeze: `../AZ_freeze_forecast_test/eval_freeze_forecast_v2.json` (`by_lead.<hour>.adopted` and `persistence`. The county ranking uses the pre-registered primary definition, and nights with the same forecast in every county count as 0).
- Dry heat: `../BA_dryheat_forecast_test/eval_dryheat_forecast_v2.json` (`by_lead.7.nbm_fill` and `persistence`).
- Forecast rain numbers in the text: `../AT_nhc_forecast_test/eval_dayahead_rain.json` (`leads.day_1`). NHC versus NBM county wind error: `nbm_2021_2024` in `eval_dayahead.json`.

Run `python build_table.py` to generate `forecast_table.json` (with the source path of each cell) and `forecast_table.md`. The count ratio is re-divided from the counts, and the hurricane loss ratio is the ratio of the two totals.
