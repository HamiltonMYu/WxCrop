# Analyses

Every analysis behind WxCrop lives in its own folder under `Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/`. A folder holds its notes (`README.md`), the rules written before the run (`policy.json`, where the analysis had one), the scripts, and the result files. The notes are the original research notes, translated into English.

## How to read a folder

1. Start with the `README.md`: question, data, method, result.
2. `policy.json` states the rules that were fixed before the data were looked at.
3. The scripts write the result files next to them.

## Paths in the scripts

The scripts were run on one machine and name its data folders. In the public copy that location reads `/path/to/WxCrop`: set it to the folder of your clone before you run a script. Large raw downloads (PRISM, gridMET, HRRR, ERA5 and similar) are not stored here. The scripts that fetch them are, and each README names the source.

## Folders

| Folder | Content |
|---|---|
| `AA_noaa_stormevents` | NOAA Storm Events download and inventory, county event damage against the storm index |
| `AB_did_causal` | Difference-in-differences, event-study and dose-response tests |
| `AC_water_table` to `AG_drainage_interval` | Flooding mechanism: modelled water table, USGS wells, a rain-driven bucket proxy, wind duration, soil drainage and the interval between storms |
| `AH_new_S` | The hurricane loss index S_storm: fit, external checks |
| `AI_hrrr_qm` | HRRR and ERA5 quantile mapping, HRRR as a wind source |
| `AJ_wmd_wells` | Water management district wells: wider measured water-level coverage |
| `AK_tree_age` | Citrus tree age and wind |
| `AM_hazard_H` | The weather-only hazard index H: physical form and fit |
| `AN_assessment` | From the H threshold to crop loss share, claim probability and dollars |
| `AO_freeze` | Freeze line: hazard, crop layer, claim probability |
| `AP_drought_heat` | Drought and heat line: hazard, crop layer, claim probability |
| `AQ_initial_value` | Initial value of annual crops on planting day, from public enterprise budgets |
| `AT_nhc_forecast_test` | Whether official NHC forecasts make H and S more accurate |
| `AU_phi0_adoption` | Adoption of the initial value in the model and the map |
| `AV_parcel_vulnerability` | Map vulnerability against the in-field weight of the loss model |
| `AW_did_H` and `AX_did_nine_rain` | Hurricane difference-in-differences by H tier, with rain and wind × rain terms |
| `AY_link_function` | Whether the bounded loss curve matters |
| `AZ_freeze_forecast_test`, `BA_dryheat_forecast_test`, `BB_nbm_tmin_debias`, `BC_forecast_paper_table` | Forecast tests for freeze and dry heat, NBM minimum temperature calibration, the forecast table of the paper |
| `BD_dollar_freeze_dryheat_test` | Dollar conversion of freeze and dry heat against recorded payments |
| `BE_review_checks` | Checks asked for by the mock reviews |
| `BF_perday_wind_table_check` | Per-day wind and rain tables |
| `BG_dry_heat_half_years` | The dry-heat index in the two half-years |
| `B_fraction_target` | Loss fraction d as the target, dollars = V × d |
| `C_censored_rma` | The censored model of RMA insured losses |
| `E_multisource` | Multi-source observation model: FSA payments, Milton EO against RMA, NASS citrus county panel |
| `G_citrus_production_track` | Citrus production as a second outcome |
| `I_regional_expansion` | Nine-state RMA panel with HURDAT wind dose |
| `K_label_coverage` | Share of RMA payments in total federal disaster compensation |
| `L_regional_yield_panel` | Five-state NASS county yield panel, independent of insurance |
| `N_map_module` | The saved county-by-month runs that the map layers read |
| `P_county_value_noncitrus` | County value of non-citrus crops, the denominator V |
| `S_parcel_flood_feature` | Parcel-level modelled inundation feature |
| `T_moisture_candidates` | Moisture candidates: AORC time structure and NWM soil moisture |
| `V_rma_label_variants` | Three definitions of the RMA label |
| `W_literature` | How other work models RMA losses |
| `X_transfer_to_uninsured` | Whether loss rates on insured land transfer to uninsured land |
| `Y_tail_fix`, `Z_periphery_fix` | Fixes for under-prediction of large counties and of 20 to 25 m/s winds |
| `_inputs` | Input tables shared by several analyses |

Four more folders contribute single files that other analyses read: `U_zero_inflated/predictions_U1_final.csv.gz` (the insured-loss unit table), `A_county_citrus_anchor`, `H_tap_tree_asset` and `M_scale_conversion`.
