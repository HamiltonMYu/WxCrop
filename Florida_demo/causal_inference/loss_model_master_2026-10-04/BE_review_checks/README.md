# BE — checks asked for by the mock reviews (2026-11-23)

Two mock reviews of the manuscript asked for intervals and for a payout-probability score in which every parameter is held out. `policy.json` was written before anything was computed. No model, parameter or product changes.

| Check | Script → result | Result |
|---|---|---|
| Uncertainty of the left-out-year scores of the hurricane model (1,837 storm county-months, county wind ≥ 18 m/s) | `check_loyo_brier.py` → `check_loyo_brier.json` | Predicted ÷ recorded total 1.018, 95% interval 0.86–1.24 from resampling the 21 years. Rank correlation 0.397 (0.27–0.48). In the ten years that hold 94% of the recorded total the left-out-year ratio runs from 0.65 (2021) to 1.52 (2012); the four largest years give 0.98 (2004), 0.80 (2017), 1.19 (2022) and 0.69 (2024). |
| Payout probability with every upstream parameter refitted in the fold (1,660 county-months with monthly maximum H ≥ 1) | same | Brier 0.1749 fully held out, against 0.1735 when only the probability layer is refitted (the published design). Reference 0.2268 from the frequency of other years, 0.2235 from the frequency of the scored rows. |
| Share of county pairs ordered correctly against outside records, counties resampled | `check_outside_intervals.py` → `check_outside_intervals.json` | Citrus production, pairs within a season: 0.684 of 493 pairs, 95% interval 0.59–0.76, 0.62–0.74 with any one season left out. UF/IFAS reports, pairs within a storm: 0.691 of 5,536 pairs, 0.64–0.73, 0.67–0.72 with any one storm left out. Every draw was above one half in both. |

`loyo_rows.csv.gz` (per-row left-out-year predictions) is rebuilt by the first script and is not in git.

## Added 2026-12-02: the equal-weight comparison index

`check_ipwt_form.py` → `check_ipwt_form.json`. The comparison index of the manuscript's Table 4 (rank correlation 0.351 on the 1,837 storm county-months) is the IPWT algebra carried to four factors with equal weights (wind, rain, ponded water, wet hours). With wind and rain alone, the two factors of IPWT, the same score is 0.398, level with the adopted model in left-out years (0.397). The manuscript therefore names the comparison as the IPWT form on the four quantities and makes no claim against the two-factor index. The factors use this project's normalisation, so 0.398 is the score of the IPWT form, not of the index of Chen et al. (2019) as published.
