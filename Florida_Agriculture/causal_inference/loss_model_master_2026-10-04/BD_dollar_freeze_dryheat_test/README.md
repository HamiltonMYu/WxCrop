# BD. Dollar conversion of freeze and dry heat against recorded payments (test run 2026-11-22, adopted 11-23)

The paper originally gave the accuracy of the dollar conversion only for hurricanes (`AN_assessment`). Here the same procedure is applied to freeze and dry heat. The design `policy.json` was written before any computation. Predicted values are taken directly from the product interface (`expected_insurance_equivalent_usd` of `assess_freeze_risk` and `assess_drought_risk`, currently deployed parameters, no refitting), so this is an in-sample check, the same as the interface check for hurricanes.

- Units: freeze = 67 counties × all county-months in November–March, 2004–2024 (7,035). Dry heat = 67 counties × 21 growing seasons of April–September (1,407, value taken on 30 September). Units are not selected by outcome.
- Recorded payment: for freeze, `I_freeze` of `AO_freeze/panel_prism_winter.csv.gz`. For dry heat, `I` of `AP_drought_heat/panel_season_spei120.csv.gz`. Both are summed over crop groups per county-month or county-season.
- Pipeline: `dollar_test.py` → `dollar_test.json` (it also writes two unit-table csv files that are not committed and can be rebuilt in 5 seconds). `paper_table.py` → `paper_table.json` / `paper_table.md` (the numbers of Supplementary Table 2 of the paper and of that sentence in the Discussion).

| | Hurricane | Freeze | Dry heat |
|---|---|---|---|
| Units with recorded payment > 100,000 USD | 215 | 159 | 201 |
| Prediction within a factor of 10 | 92% | 94% | 98% |
| Prediction within a factor of 5 | 80% | 79% | 87% |
| Prediction within a factor of 2 | 40% | 40% | 48% |
| Median of predicted ÷ recorded | 0.75 | 0.93 | 1.15 |
| Units where the index reaches the lowest tier | 1,188 | 1,834 | 819 |
| Of these, with recorded payment | 28% | 13% | 24% |
| Total predicted ÷ total recorded (units reaching the lowest tier) | 0.92 | 1.65 | 1.66 |

The hurricane column reads `AN_assessment/assessment_vs_rma_all_storm_county_months_v4.csv`, which contains only county-months with H ≥ 1.

How to read it:
- The first four rows cover only units with large payments, so they cannot detect "money predicted where nothing was paid". Most units that reach the lowest tier have no payment (freeze 87%), and the model still gives an amount, so the totals for freeze and dry heat are about 1.65 times too high.
- Selected by prediction (prediction > 100,000 USD and lowest tier reached): of 417 hurricane units 48% are within a factor of 10, of 544 freeze units 25%, and of 364 dry heat units 41% (`pred_gt_100k_and_elevated` in `paper_table.json`).
- The interface also gives dollars for units whose index is below the lowest tier: 5,201 ordinary freeze county-months total 358 million USD predicted against 12.5 million recorded, and 588 dry heat county-seasons 114 million against 48 million. This is the known behavior of LC(S) at very small S (the within-county dispersion has no point mass at zero payment, see `AN_assessment/README.md`). Dollars are meaningful only at or above the lowest tier.
- Using the panel's own seasonal insured amount and coverage tier for dry heat changes the result very little (total ratio 1.62 versus 1.66).
