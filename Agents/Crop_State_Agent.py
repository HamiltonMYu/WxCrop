"""Crop state of a parcel on a date, from the map calendar: lifecycle, growth stage and seasonal progress.

It does not inspect hazards or choose damage fractions.
"""
from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Mapping


_CALENDAR_PATH = Path(__file__).resolve().parent.parent / "Florida_Agriculture" / "crop_calendar.json"


def _text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _lifecycle(parcel: Mapping[str, Any]) -> str | None:
    value = _text(parcel.get("lifecycle"))
    if value:
        return value.casefold()
    return None


def _number(parcel: Mapping[str, Any], *names: str) -> float | None:
    for name in names:
        value = parcel.get(name)
        if value in (None, ""):
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None


def _first_text(parcel: Mapping[str, Any], *names: str) -> str | None:
    for name in names:
        value = _text(parcel.get(name))
        if value:
            return value
    return None


def _calendar_registry() -> Dict[str, Any]:
    return _read_calendar_registry(_CALENDAR_PATH.stat().st_mtime_ns)


@lru_cache(maxsize=1)
def _read_calendar_registry(modified_ns: int) -> Dict[str, Any]:
    import json
    return json.loads(_CALENDAR_PATH.read_text(encoding="utf-8"))


def _event_date(event: Mapping[str, Any] | None) -> datetime | None:
    value = (event or {}).get("date") or (event or {}).get("end") or (event or {}).get("start")
    if value in (None, ""):
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        try:
            parsed = datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError:
            return None
    return parsed


def perennial_phenology(cal_key: str, crop: str | None, month: int) -> Dict[str, Any]:
    """Sourced typical phases; deliberately no inferred numeric value fraction."""
    entries = (_calendar_registry().get("phenology") or {}).get("entries") or {}
    key = (crop or "").strip().casefold()
    entry = next((e for e in entries.values()
                  if key in [a.casefold() for a in e["aliases"]]), entries.get(cal_key))
    if not entry:
        return {"label": "Stage unknown; species calendar required", "sources": []}
    labels = [p["label"] for p in entry["phases"] if month in p["months"]]
    return {"label": " / ".join(labels) or entry["default_label"],
            "sources": entry["source_urls"]}


NO_STAGE = "Planting / harvest status unknown"      # the date lies outside every planting of the region and its month is not a harvest month (same label as the map)


def _calendar_progress(start_mmdd: str, maturity_days: float, date: datetime) -> float | None:
    month, day = (int(value) for value in start_mmdd.split("-"))
    planted = date.replace(month=month, day=day)
    if planted > date:
        planted = planted.replace(year=planted.year - 1)
    progress = (date - planted).total_seconds() / 86400 / float(maturity_days)
    return progress if 0 <= progress <= 1.15 else None


def enrich_parcel_crop_state(
    parcel: Mapping[str, Any], *, event: Mapping[str, Any] | None = None,
) -> Dict[str, Any]:
    """Fill lifecycle, stage, maturity, and progress from the map calendar.

    Explicit caller observations always win. Calendar-derived values retain an
    explicit source label because they are representative, not parcel observations.
    """
    enriched = dict(parcel)
    date = _event_date(event)
    cal_key = _first_text(enriched, "cal_key", "crop_group", "CROP2023")
    calendar = (_calendar_registry().get("calendars") or {}).get(cal_key or "")
    if date is None or not calendar:
        return enriched
    region = _first_text(enriched, "Region", "region") or "C"
    regional = (calendar.get("by_region") or {}).get(region) or {}
    lifecycle = _text(calendar.get("type"))
    if not enriched.get("lifecycle") and lifecycle:
        enriched["lifecycle"] = lifecycle
    harvest_months = regional.get("harvest_months") or calendar.get("harvest_months") or []
    stage = None
    progress = None
    if lifecycle == "continuous":
        stage, progress = "Year-round standing production", 1.0
    elif lifecycle == "perennial":
        phase = perennial_phenology(cal_key, _first_text(enriched, "specific_crop", "Crop", "crop"), date.month)
        stage = ("Standing forage; biomass depends on management"
                 if cal_key == "Forage" else phase["label"])
        enriched["calendar_phenology_source_urls"] = phase["sources"]
        enriched["calendar_value_fraction_status"] = "not_inferable_from_phenology"
        # Preserve explicit caller observations, including a measured zero. Never
        # turn harvest-calendar membership into a numeric current-value fraction.
    elif lifecycle not in {None, "none"}:
        candidates = []
        for planting in regional.get("plantings") or calendar.get("plantings") or []:
            if planting.get("start") and planting.get("maturity_days"):
                value = _calendar_progress(
                    str(planting["start"]), float(planting["maturity_days"]), date,
                )
                if value is not None:
                    candidates.append(value)
        if candidates:
            progress = min(1.0, max(candidates))
            if progress < 0.12:
                stage = "Just planted / emergence"
            elif progress < 0.45:
                stage = "Vegetative growth"
            elif progress < 0.75:
                stage = "Flowering / fruiting"
            elif progress < 1.0:
                stage = "Near maturity / pre-harvest"
            else:
                stage = "Harvest"
        else:
            stage = "Harvest" if date.month in harvest_months else NO_STAGE
            progress = 1.0 if date.month in harvest_months else None
    if stage and not enriched.get("growth_stage"):
        enriched["growth_stage"] = stage
        enriched["growth_stage_source"] = "representative_map_calendar"
    if progress is not None and enriched.get("seasonal_progress") is None:
        enriched["seasonal_progress"] = progress
    if lifecycle == "perennial" and not enriched.get("fruit_maturity"):
        enriched["fruit_maturity"] = stage
        enriched["fruit_maturity_source"] = "representative_map_calendar"
    refs = list(enriched.get("crop_state_source_refs") or [])
    for url in enriched.get("calendar_phenology_source_urls") or []:
        if url not in refs:
            refs.append(url)
    if "Florida_Agriculture/crop_calendar.json" not in refs:
        refs.append("Florida_Agriculture/crop_calendar.json")
    enriched["crop_state_source_refs"] = refs
    return enriched
