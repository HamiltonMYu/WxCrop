# Agents

The Python modules behind the WxCrop page and chat. One line per module, taken from the module's own description; this file lists what exists today.
Features that were removed are recorded in [`docs/RETIRED_FEATURES.md`](../docs/RETIRED_FEATURES.md).

## Weather and hazard layers

| Module | What it does |
|---|---|
| [`On_Demand_Weather.py`](On_Demand_Weather.py) | Lazy, memory-only weather overlays for the Florida interactive maps. |
| [`Hazard_Layers.py`](Hazard_Layers.py) | Hazard-specific weather input layers and hazard index layers (grid), 2004-present, fetched on demand. |
| [`Forecast_Weather.py`](Forecast_Weather.py) | On-demand seven-day NOAA forecast inputs for the existing weather contract. |
| [`Nhc_Live.py`](Nhc_Live.py) | Live NHC tropical-cyclone wind for the forecast window (today .. today + 7 UTC days). |
| [`Daily_Rain.py`](Daily_Rain.py) | Daily (UTC) AORC rain on its native grid, and Florida-land averaging of one grid onto another. |
| [`Weather_Counties.py`](Weather_Counties.py) | County weather means on a fixed 1 km equal-area integration grid. |
| [`Fz_Tiers.py`](Fz_Tiers.py) | Single source for the freeze-index (Fz_C, degC-equivalent) tier thresholds and the claim-frequency notes that go with them. The thresholds are the square roots of the p50, p90 and p97 of Fz over the exposed county-months of the insured winter panel, rounded to one decimal (AO_freeze/Fz_calibration_table_v6.py writes the table, test_cases/test_fz_tiers.py checks that the rounded values still match it). Used by County_Daily_Freeze (map bins), Hazard_Layers (layer metadata) and Geospatial_Loss_Reporting_Agent (answer tier and note). |

## County values and crop loss

| Module | What it does |
|---|---|
| [`County_Daily_Index.py`](County_Daily_Index.py) | Daily county hurricane inputs and index for any date: county wind (90th percentile), standardised rain z, H and S by crop group. |
| [`County_Daily_Freeze.py`](County_Daily_Freeze.py) | Daily county freeze inputs and index for any date, the freeze counterpart of County_Daily_Index. |
| [`County_Daily_Drought.py`](County_Daily_Drought.py) | Daily county drought-heat values for any date: season-to-date Dz, the seasonal 120-day deficit, S by crop group. |
| [`Geospatial_Loss_Reporting_Agent.py`](Geospatial_Loss_Reporting_Agent.py) | County loss layers and assessments for the three hazard lines (hurricane, freeze, drought and heat). |
| [`County_Group_Presence.py`](County_Group_Presence.py) | Where each RMA crop group is grown: mapped FSAID acreage by county and crop group, from the latest FSAID version. Used by the county loss map to separate "this crop is grown here" from "not grown here" (crop-group view). Cached in runtime/county_group_acres.json. |

## Crop map and crop data

| Module | What it does |
|---|---|
| [`Florida_Crop_Agent.py`](Florida_Crop_Agent.py) | Florida Crop Viewer — pluggable crop-visualization module (independent of Hurricane Viewer). |
| [`FSAID_Source_Registry.py`](FSAID_Source_Registry.py) | Versioned FSAID selection with disclosed temporal gap filling. |
| [`County_Crop_State.py`](County_Crop_State.py) | County crop composition from complete, versioned FSAID attributes. |
| [`Crop_State_Agent.py`](Crop_State_Agent.py) | Crop state of a parcel on a date, from the map calendar: lifecycle, growth stage and seasonal progress. |
| [`Crop_Key_Fallback.py`](Crop_Key_Fallback.py) | Calendar key for FSAID parcels whose baked-in cal_key is "Unknown": looked up from the FSAID crop name in Florida_Agriculture/crop_mapping.json (the same table the .fgb builds use), so crop names added to the table take effect without rebuilding the parcel files. |
| [`Crop_Value_Agent.py`](Crop_Value_Agent.py) | Deterministic parcel Value-at-Risk service for crop-damage synthesis. |
| [`Crop_Source_Audit.py`](Crop_Source_Audit.py) | Version-gated crop ingest rules; one-shot, use-driven metadata checks. |
| [`Crop_Source_Query.py`](Crop_Source_Query.py) | Bounded, read-only point queries of the frozen statewide source comparison. |
| [`Florida_Counties.py`](Florida_Counties.py) | Florida counties: map centre and zoom level for the chat's zoom_to_county action. |

## Chat agent

| Module | What it does |
|---|---|
| [`Crop_Chat_Agent.py`](Crop_Chat_Agent.py) | Crop Chat Agent — AI assistant for the Florida Crop Viewer page. |
| [`Crop_Answer_Audit.py`](Crop_Answer_Audit.py) | Independent answering with a private, fallible question schema. |
| [`Crop_Weather_Tools.py`](Crop_Weather_Tools.py) | Chat adapters for the map's shared weather service and browser context. |
| [`Codex_CLI_Chat_Backend.py`](Codex_CLI_Chat_Backend.py) | Chat Completions compatibility layer backed by ``codex exec``. |

## Chat agent: contracts, evidence and checks

| Module | What it does |
|---|---|
| [`Crop_Answer_Selections.py`](Crop_Answer_Selections.py) | Build an answer from model-selected, host-verified observations only. |
| [`Crop_Context_Budget.py`](Crop_Context_Budget.py) | Lossless references for duplicated context; full observations stay in the trace. |
| [`Crop_Evidence_Adapters.py`](Crop_Evidence_Adapters.py) | Host observation -> supported facts. No reference data, question IDs or APIs. |
| [`Crop_Evidence_Readiness.py`](Crop_Evidence_Readiness.py) | Conservative receipt reuse: preserve missing-key encoding and float evaluation order. |
| [`Crop_Evidence_Rules.py`](Crop_Evidence_Rules.py) | Bounded planner with exact integer partition rules; no float sum reassociation. |
| [`Crop_Identification.py`](Crop_Identification.py) | Exact dynamic program for registered finite binary-area models, N <= 12. |
| [`Crop_Input_Quality.py`](Crop_Input_Quality.py) | Input screening rules, never truth/accuracy or a loss prediction. |
| [`Crop_Intent_Contracts.py`](Crop_Intent_Contracts.py) | Source-grounded categorical constraints for a bounded instruction grammar. |
| [`Crop_LLM_Translation.py`](Crop_LLM_Translation.py) | Context-complete LLM review with deterministic schema/provenance validation. |
| [`Crop_Planning_Contracts.py`](Crop_Planning_Contracts.py) | Typed planner metadata: results, presentation constraints and unresolved choices. |
| [`Crop_Protocol.py`](Crop_Protocol.py) | Shared, lossless Crop answer protocol for API and CLI transports. |
| [`Crop_Query_Contracts.py`](Crop_Query_Contracts.py) | Bounded parcel expressions, execution receipts and host-owned result rendering. |
| [`Crop_Request_Coverage.py`](Crop_Request_Coverage.py) | Bounded, source-anchored checks independent of the LLM's task inventory. |
| [`Crop_Schema_Review.py`](Crop_Schema_Review.py) | Bounded pre-freeze review of planner-declared semantic blockers. |
| [`Crop_Semantic_Contract.py`](Crop_Semantic_Contract.py) | Legacy bounded interpretation checks, retained for historical replay tests. |
| [`Crop_Task_Agent.py`](Crop_Task_Agent.py) | Shared bounded-task entry for Crop experiments with host-provided tools. |
| [`Crop_Task_Contract.py`](Crop_Task_Contract.py) | Request-local task memory owned by the host, separate from mutable evidence. |
| [`Crop_Tool_Contracts.py`](Crop_Tool_Contracts.py) | Public tool argument contracts and host-issued, queued-only action receipts. |
| [`Crop_Tool_Selections.py`](Crop_Tool_Selections.py) | Bounded, source-checked answer views over host-recorded public tool results. |
| [`Crop_Trace.py`](Crop_Trace.py) | Host-owned, append-only observations; no model-supplied completeness flags. |
| [`Crop_Trace_Monitor.py`](Crop_Trace_Monitor.py) | Public-information monitor for the bounded identification pilot. |
| [`Deterministic_Ranking.py`](Deterministic_Ranking.py) | Shared deterministic ranking engine for typed local domain adapters. |
| [`Map_Answer_Reliability.py`](Map_Answer_Reliability.py) | Deterministic reliability controls for answers about interactive-map data. |

## Shared utilities

| Module | What it does |
|---|---|
| [`File_Lock.py`](File_Lock.py) | Advisory file locks that work on POSIX (fcntl) and on Windows (msvcrt). |

## Where requests enter

- Map layers: `api.py` `/v1/weather/*` → `On_Demand_Weather.get_weather_service()`; the hazard-specific layers are registered by `Hazard_Layers.register`.
- County crop loss and assessments: `api.py` `/v1/crop/storm-index`, `/v1/crop/storm-assessment`, `/v1/crop/county-h` → `Geospatial_Loss_Reporting_Agent` and the `County_Daily_*` modules.
- Chat: `api.py` `/v1/crop/chat` → `Crop_Chat_Agent.run_chat` → `Crop_Answer_Audit.run` (default) with the tools of `Crop_Chat_Agent` and `Crop_Weather_Tools`.
