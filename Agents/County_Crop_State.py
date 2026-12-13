"""County crop composition from complete, versioned FSAID attributes.

Shares use mapped parcel acreage, never parcel counts or the viewport subset.
Calendar stages are representative estimates, not observations or insured area.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path

from Agents.Crop_State_Agent import enrich_parcel_crop_state
from Agents.FSAID_Source_Registry import select_source, county_name_key as county_key
from Agents.Florida_Crop_Agent import get_crop_calendar

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ("COUNTY", "CROP2023", "ACRES2023", "cal_key", "Region")
READ_FIELDS = FIELDS + ("Crop",)   # Crop lets parcels with cal_key "Unknown" take their key from the crop-name table


def aggregate_attributes(frame):
    """Reduce attributes before caching; unknown/invalid values remain explicit."""
    import numpy as np
    import pandas as pd

    df = frame[[f for f in READ_FIELDS if f in frame.columns]].copy()
    if "Crop" in df.columns:
        from Agents.Crop_Key_Fallback import resolve_cal_key
        df["cal_key"] = [resolve_cal_key(c, k) for c, k in zip(df["Crop"], df["cal_key"])]
        df = df.drop(columns=["Crop"])
    for field in ("COUNTY", "CROP2023", "cal_key", "Region"):
        df[field] = df[field].fillna("").astype(str).str.strip()
    df["COUNTY"] = df["COUNTY"].map(county_key)
    df["CROP2023"] = df["CROP2023"].replace("", "Unknown")
    area = pd.to_numeric(df["ACRES2023"], errors="coerce")
    valid = np.isfinite(area) & (area > 0)
    df["area_acres"] = area.where(valid, 0.0)
    df["invalid_area_count"] = (~valid).astype(int)
    df["parcel_count"] = 1
    return df.groupby(["COUNTY", "CROP2023", "cal_key", "Region"], dropna=False)[
        ["area_acres", "invalid_area_count", "parcel_count"]
    ].sum().reset_index().to_dict("records")


@lru_cache(maxsize=2)
def _source_groups(path, modified_ns, size, field_map):
    import pyogrio

    mapping = dict(field_map)
    df = pyogrio.read_dataframe(path, read_geometry=False, columns=list(mapping.values()))
    return aggregate_attributes(df.rename(columns={native: canonical for canonical, native in mapping.items()}))


def _breakdown(areas, total):
    return [{"name": name, "area_acres": float(area), "share": float(area / total)}
            for name, area in sorted(areas.items(), key=lambda item: (-item[1], item[0]))
            if total > 0 and area > 0]


def summarize_counties(groups, names, target_date, calendar):
    buckets = {county_key(name): {"name": name, "crops": defaultdict(float),
               "stages": defaultdict(float), "parcels": 0, "invalid": 0} for name in names}
    unassigned = 0
    for row in groups:
        county = buckets.get(row["COUNTY"])
        if county is None:
            unassigned += int(row["parcel_count"])
            continue
        county["parcels"] += int(row["parcel_count"])
        county["invalid"] += int(row["invalid_area_count"])
        area = float(row["area_acres"])
        county["crops"][row["CROP2023"]] += area
        cfg = calendar.get("calendars", {}).get(row["cal_key"])
        if cfg and cfg.get("type") == "none":
            stage = "No crop cycle"
        elif not cfg or (cfg.get("by_region") and row["Region"] not in cfg["by_region"]):
            stage = "Unknown"
        else:
            state = enrich_parcel_crop_state(row, event={"date": target_date})
            stage = state.get("growth_stage") or "Unknown"
        county["stages"][stage] += area
    result = []
    for county in buckets.values():
        total = sum(county["crops"].values())
        crops = _breakdown(county["crops"], total)
        stages = _breakdown(county["stages"], total)
        result.append({"county": county["name"], "status": "available" if total > 0 else "no_data",
                       "parcel_count": county["parcels"], "invalid_area_count": county["invalid"],
                       "mapped_area_acres": total, "dominant_crop": crops[0]["name"] if crops else None,
                       "crops": crops, "calendar_stages": stages,
                       "calendar_known_share": 1 - county["stages"].get("Unknown", 0) / total if total else None})
    return result, unassigned


def get_county_crop_state(target_date: str):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", target_date):
        raise ValueError("target_date must use YYYY-MM-DD")
    selected_date = date.fromisoformat(target_date).isoformat()
    source = select_source(selected_date)
    geometry = json.loads((ROOT / "web/data/fl_counties.geojson").read_text())
    names = [feature["properties"]["NAME"] for feature in geometry["features"]]
    calendar = get_crop_calendar()
    groups = []
    stat = source.path.stat()
    groups = _source_groups(str(source.path), stat.st_mtime_ns, stat.st_size,
                            tuple((field, source.field_map[field]) for field in READ_FIELDS))
    counties, unassigned = summarize_counties(groups, names, selected_date, calendar)
    warnings = ["Mapped acreage is not insured acreage. Calendar stages are estimates, not observed crop health.",
                "County assignment uses each source parcel's COUNTY attribute; shares include fallow and non-crop classes."]
    if not source.strict_prior_satisfied:
        warnings.append("Earliest available FSAID classification is used as a temporal proxy, not an observation for the selected date.")
    return {"schema_version": "county-crop-state/v1", "date": selected_date,
            "counties": counties, "metadata": {"source": source.metadata(),
            "area_unit": "acre", "weighting": "mapped_parcel_acreage",
            "stage_source": "representative_map_calendar", "observed_crop_health": False,
            "unassigned_parcel_count": unassigned,
            "source_parcel_count": sum(int(row["parcel_count"]) for row in groups),
            "classes": calendar["classes"], "warnings": warnings}}
