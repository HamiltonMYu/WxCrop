from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# WxCrop API: the crop stack of NASA-Graph-Agent (weather layers + crop map + hazard lines + crop chat),
# split out on 2026-10-19. No dataset-search router, no Neo4j.
app = FastAPI(title="WxCrop API", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None)   # no interactive API pages

@app.middleware("http")
async def _per_query_cost_circuit_breaker(request: Request, call_next):
    """Give every HTTP input one aggregate $10 paid-API budget."""
    from pipeline_cost_guard import (
        PipelineCostLimitExceeded,
        budget_snapshot,
        query_cost_scope,
    )

    with query_cost_scope(label=f"{request.method} {request.url.path}") as query_id:
        try:
            response = await call_next(request)
        except PipelineCostLimitExceeded as exc:
            response = JSONResponse(status_code=402, content=exc.to_dict())
            response.headers["X-Pipeline-Cost-Query-ID"] = query_id
            response.headers["X-Pipeline-Cost-Limit-USD"] = f"{exc.limit_usd:.2f}"
            response.headers["X-Pipeline-Cost-Spent-USD"] = f"{exc.spent_usd:.6f}"
            response.headers["X-Pipeline-Cost-Reserved-USD"] = f"{exc.reserved_usd:.6f}"
            return response
        snapshot = budget_snapshot(query_id)
        response.headers["X-Pipeline-Cost-Query-ID"] = query_id
        response.headers["X-Pipeline-Cost-Limit-USD"] = f"{snapshot['limit_usd']:.2f}"
        response.headers["X-Pipeline-Cost-Spent-USD"] = f"{snapshot['spent_usd']:.6f}"
        response.headers["X-Pipeline-Cost-Reserved-USD"] = f"{snapshot['reserved_usd']:.6f}"
        return response

_cors_origins = [
    item.strip()
    for item in os.getenv("CORS_ALLOW_ORIGINS", "*").split(",")
    if item.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Optional plug-in (connections.py): which outside accounts are connected and what each one switches on.
try:
    from connections import router as _connections_router
    app.include_router(_connections_router)
except ImportError:
    pass


@app.get("/")
def health() -> dict:
    return {"status": "ok", "service": "wxcrop"}

@app.get("/v1/public-map-config")
def public_map_config() -> JSONResponse:
    """Return browser-safe map configuration loaded from the runtime environment.

    CARTO basemap keys are public browser credentials: Leaflet must include the
    key in its tile requests. Keeping it in the environment avoids committing it
    to source control, but it is still visible to visitors in browser devtools.
    """
    carto_api_key = os.getenv("CARTO_API", "").strip()
    return JSONResponse(
        content={"carto_basemap_api_key": carto_api_key},
        headers={"Cache-Control": "no-store"},
    )


# ── Lazy remote weather layers for the interactive maps ─────────────────────

@app.get("/v1/weather/catalog")
def v1_weather_catalog() -> JSONResponse:
    """Describe the three remote layers without contacting any data source."""
    from Agents.On_Demand_Weather import get_weather_service

    return JSONResponse(
        content=get_weather_service().catalog(),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/v1/weather/overlay/{layer}")
def v1_weather_overlay(
    layer: str,
    date: str,
    bbox: str = "-87.8,24.2,-79.8,31.2",
) -> JSONResponse:
    """Fetch and render one source only after its layer/date is requested.

    The returned PNG is an in-memory data URL.  Neither the source object nor
    the rendered image is written to the application's local filesystem.
    """
    from Agents.On_Demand_Weather import WeatherDataError, get_weather_service

    try:
        bounds = tuple(float(item.strip()) for item in bbox.split(","))
        if len(bounds) != 4:
            raise ValueError
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="bbox must be west,south,east,north") from exc
    try:
        result = get_weather_service().overlay(layer, date, bounds)
    except WeatherDataError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return JSONResponse(content=result, headers={"Cache-Control": "no-store"})


@app.get("/v1/weather/counties/{layer}")
def v1_weather_counties(layer: str, date: str) -> JSONResponse:
    """Lazy, date-specific county means; no weather arrays are persisted."""
    from Agents.On_Demand_Weather import WeatherDataError, get_weather_service
    try:
        result = get_weather_service().counties(layer, date)
    except WeatherDataError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return JSONResponse(content=result, headers={"Cache-Control": "no-store"})


@app.get("/v1/weather/snapshot/{layer}")
def v1_weather_snapshot(layer: str, date: str) -> JSONResponse:
    """A selected day's complete Florida image, rendered once for pan/zoom reuse."""
    from Agents.On_Demand_Weather import WeatherDataError, get_weather_service
    try:
        result = get_weather_service().snapshot(layer, date)
    except WeatherDataError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return JSONResponse(content=result, headers={"Cache-Control": "no-store"})


# ── Crop Viewer module (FSAID Florida agriculture) ───────────────────────────
# Pluggable/detachable module: remove these routes + Agents/Florida_Crop_Agent.py +
# Florida_demo/ + web/crop.js + the 3 additions in index.html to fully remove it.

@app.get("/v1/crop/source-audit")
def crop_source_audit() -> dict:
    from Agents.Crop_Source_Audit import get_status
    return get_status()


@app.post("/v1/crop/source-audit/check-if-due")
def crop_source_audit_check_if_due() -> dict:
    """Map-open activity: launch one metadata-only check if stale; never wait."""
    from Agents.Crop_Source_Audit import request_check_if_due
    return request_check_if_due()


@app.get("/v1/crop/source-comparison")
def crop_source_comparison(parcel_id: str, target_date: str, base_year: Optional[int] = None) -> dict:
    """Local annual composition for one versioned parcel; no remote data fetch."""
    from Agents.Crop_Source_Query import get_comparison
    try:
        return get_comparison(parcel_id, target_date, base_year)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (OSError, KeyError) as exc:
        raise HTTPException(status_code=503, detail="Crop-source comparison unavailable; retry later") from exc


@app.get("/v1/crop/parcels")
def crop_parcels(bbox: str, limit: int = 7000, target_date: Optional[str] = None,
                 county: Optional[str] = None) -> dict:
    """bbox='minx,miny,maxx,maxy' (WGS84) -> GeoJSON of FSAID parcels within the view."""
    from Agents.Florida_Crop_Agent import get_crop_parcels
    try:
        return get_crop_parcels(bbox, limit, target_date, county=county)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/v1/crop/counties")
def crop_counties(target_date: str) -> dict:
    """Whole-source, acreage-weighted county composition and calendar estimates."""
    from Agents.County_Crop_State import get_county_crop_state
    try:
        return get_county_crop_state(target_date)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/v1/crop/calendar")
def crop_calendar() -> dict:
    from Agents.Florida_Crop_Agent import get_crop_calendar
    return get_crop_calendar()


@app.get("/v1/crop/value_age")
def crop_value_age() -> dict:
    from Agents.Florida_Crop_Agent import get_value_age
    return get_value_age()


@app.get("/v1/crop/economic-values")
def crop_economic_values() -> dict:
    """Absolute crop-output and perennial-asset values used for automatic parcel VaR."""
    from Agents.Crop_Value_Agent import get_economic_value_registry
    return get_economic_value_registry()


class CropChatRequest(BaseModel):
    messages: list
    map_state: Optional[dict] = None


@app.post("/v1/crop/chat")
def crop_chat(req: CropChatRequest) -> dict:
    from Agents.Crop_Chat_Agent import run_chat
    if not req.messages:
        return {"reply": "Empty message.", "actions": []}
    try:   # no model connected: say how to connect one instead of failing inside the agent
        from connections import chat_ready
        ready, how = chat_ready()
    except ImportError:
        ready, how = True, ""
    if not ready:
        return {"reply": how, "actions": [], "meta": {"answer_mode": "not_connected"}}
    return run_chat(req.messages, req.map_state)


@app.get("/v1/crop/storm-index")
def crop_storm_index(date: str = "2024-10-10", hazard: str = "hurricane") -> dict:
    """County x crop-group loss index. Hurricane: the largest daily S over the 30 days that end on the date, read from the research table (2004-2024) or the cache; days that are not
    cached return 202 with the number of missing days (start the computation with POST /v1/crop/storm-index/compute). Freeze and drought: precomputed daily values."""
    from fastapi.responses import JSONResponse
    from Agents.Geospatial_Loss_Reporting_Agent import load_storm_index_day, load_freeze_index_day, load_drought_index_day
    from Agents.County_Daily_Index import NotCached
    try:
        return load_drought_index_day(date) if hazard == "drought" else (load_freeze_index_day(date) if hazard == "freeze" else load_storm_index_day(date))
    except NotCached as exc:
        return JSONResponse(status_code=202, content={"status": "not_cached", "detail": str(exc), **_daily_module(hazard).job_status(date)})
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _daily_module(hazard: str):
    """The module that holds the daily county values of a hazard and computes missing days ."""
    if hazard == "freeze":
        from Agents import County_Daily_Freeze as module
    elif hazard == "drought":
        from Agents import County_Daily_Drought as module
    elif hazard in ("hurricane", "storm"):
        from Agents import County_Daily_Index as module
    else:
        raise HTTPException(status_code=400, detail=f"daily county computation is not available for {hazard}")
    return module


MAX_COMPUTE_JOBS = int(os.getenv("WXCROP_MAX_COMPUTE_JOBS", "4"))   # computations of a date that run at the same time, over the three hazards


def _check_compute_request(date: str) -> None:
    """Only dates of the research period up to the end of the forecast window, and a cap on the computations that run at once."""
    import datetime as _dt
    try:
        day = _dt.date.fromisoformat(date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid date; use YYYY-MM-DD") from exc
    last = _dt.date.today() + _dt.timedelta(days=7)
    if not (_dt.date(2004, 1, 1) <= day <= last):
        raise HTTPException(status_code=400, detail=f"date outside the supported period 2004-01-01 to {last.isoformat()}")
    from Agents import County_Daily_Index, County_Daily_Freeze, County_Daily_Drought
    modules = (County_Daily_Index, County_Daily_Freeze, County_Daily_Drought)
    if any(m.JOBS.get(date, {}).get("status") == "running" for m in modules):
        return   # a computation of this date is under way already, the call only reads its status
    if sum(1 for m in modules for job in list(m.JOBS.values()) if job.get("status") == "running") >= MAX_COMPUTE_JOBS:
        raise HTTPException(status_code=429, detail="Several computations are running. Try again in a minute.")


@app.post("/v1/crop/storm-index/compute")
def crop_storm_index_compute(date: str, hazard: str = "hurricane") -> dict:
    """Compute and cache the missing days of the 30-day window of a date in the background (about 5 s per day, four at a time)."""
    import re
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise HTTPException(status_code=400, detail="invalid date; use YYYY-MM-DD")
    _check_compute_request(date)
    module = _daily_module(hazard)
    try:
        module.start_job(date)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return module.job_status(date)


@app.get("/v1/crop/storm-index/status")
def crop_storm_index_status(date: str, hazard: str = "hurricane") -> dict:
    return _daily_module(hazard).job_status(date)


@app.get("/v1/crop/county-h")
def crop_county_h(date: str) -> dict:
    """County values of the hurricane hazard index for one date: wind (90th percentile), standardised rain, H and tier. A date outside the research table is computed once (about 5 s) and cached."""
    from Agents.County_Daily_Index import county_h
    try:
        return county_h(date)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"weather inputs unavailable for {date}: {str(exc)[:200]}") from exc


@app.get("/v1/crop/storm-assessment")
def crop_storm_assessment(county: str, date: str = "2024-10-10", window_days: int = 30, hazard: str = "hurricane", include_dollars: bool = False) -> dict:
    """H gate -> per-crop S_g / claim probability -> dollars for one county and day. Hurricane: window_days = days that end on the date (30 by default); dates outside 2004-2024 are computed once and cached."""
    from Agents.Geospatial_Loss_Reporting_Agent import assess_storm_risk, assess_freeze_risk, apply_dollar_policy, assess_drought_risk
    if hazard == "drought":
        try:
            return apply_dollar_policy(assess_drought_risk(county, date), include_dollars)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    if hazard == "freeze":
        try:
            return apply_dollar_policy(assess_freeze_risk(county, date, min(window_days, 3)), include_dollars)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        return apply_dollar_policy(assess_storm_risk(county, date, window_days), include_dollars)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"weather inputs unavailable for {date}: {str(exc)[:200]}") from exc


