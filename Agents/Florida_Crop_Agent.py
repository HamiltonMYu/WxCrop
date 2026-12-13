"""
Florida Crop Viewer — pluggable crop-visualization module (independent of Hurricane Viewer).

Data: versioned FSAID statewide agricultural lands (ALG), reprojected to WGS84 and
      simplified as separate FlatGeobuf artifacts. Query/event time is routed by the
      strict-prior source policy in FSAID_Source_Registry.
Crop type comes from the CROP2023 field; growth stage is inferred client-side from the
date + crop_calendar.json.

The runtime is read-only. Data build/migration scripts live under Florida_Agriculture/.

API:
  get_crop_parcels(bbox, limit) -> GeoJSON FeatureCollection (parcels within the map-view bbox)
  get_crop_calendar()           -> crop-calendar dict
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple

from Agents.FSAID_Source_Registry import select_source

_DATA_DIR = Path(__file__).resolve().parent.parent / "Florida_Agriculture"
_FGB = _DATA_DIR / "alg_4326.fgb"
_CALENDAR = _DATA_DIR / "crop_calendar.json"
_VALUE_AGE = _DATA_DIR / "crop_value_age.csv"
_INITIAL_VALUE = _DATA_DIR / "crop_initial_value.csv"   # annual crops: establishment-cost share at risk from planting day (2026-10-19)

# Max parcels returned per view; above this, return tooMany so the client prompts to zoom in
_MAX_FEATURES = 7000

# Only return the fields the client needs (these columns exist in the FGB)
# Crop = specific crop (421 classes); CROP2023 = 14 coarse classes (used for map coloring)
_PROPS = ["ALG_ID", "PermitID", "COUNTY", "WMD", "Crop", "CROP2023", "ACRES2023",
          "Irrig2023", "IRRIG_SYS", "CROPSOURCE",
          "Region", "cal_key"]  # Region=N/C/S; cal_key -> calendars[cal_key] (region-aware)

_CALENDAR_CACHE: Dict[str, Any] | None = None
_CALENDAR_CACHE_MTIME: int | None = None


def get_crop_calendar() -> Dict[str, Any]:
    global _CALENDAR_CACHE, _CALENDAR_CACHE_MTIME
    modified_ns = _CALENDAR.stat().st_mtime_ns
    if _CALENDAR_CACHE is None or _CALENDAR_CACHE_MTIME != modified_ns:
        with open(_CALENDAR, encoding="utf-8") as f:
            _CALENDAR_CACHE = json.load(f)
        _CALENDAR_CACHE_MTIME = modified_ns
    return _CALENDAR_CACHE


_VALUE_AGE_CACHE: Dict[str, Any] | None = None


def get_value_age() -> Dict[str, Any]:
    """Perennial value-age params keyed by cal_key (from crop_value_age.csv).
    `floor_f` is a float only if present; MISSING / N/A / range strings -> None so the
    client shows '(missing parameters)' instead of computing on a guessed value."""
    global _VALUE_AGE_CACHE
    if _VALUE_AGE_CACHE is None:
        import csv
        out: Dict[str, Any] = {}
        if _VALUE_AGE.exists():
            with open(_VALUE_AGE, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    def _num(v):
                        try:
                            return float(v)
                        except (TypeError, ValueError):
                            return None  # MISSING / N/A / range -> not a usable single value
                    out[row["cal_key"]] = {
                        "profile": row.get("value_age_profile"),
                        "lifecycle": row.get("lifecycle"),
                        # fix value = ERROR BAR over tree age: [fix_floor (just-planted), fix_ceiling (mature)].
                        # None if MISSING (client then shows "(missing parameters)").
                        "fix_floor": _num(row.get("fix_floor")),
                        "fix_ceiling": _num(row.get("fix_ceiling")),
                    }
        # Annual crops (2026-10-19, AU): establishment-cost share s of season cost, sunk on planting day (UF/IFAS, UGA enterprise
        # budgets; crop_initial_value.csv). The map uses v = max(p, s) while a planting is in the field; the loss models use the
        # same floor in phi. Keys are calendar keys (Tomatoes, Peanuts, ...), disjoint from the perennial cal_keys above.
        if _INITIAL_VALUE.exists():
            with open(_INITIAL_VALUE, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    try:
                        share = float(row.get("establishment_share"))
                    except (TypeError, ValueError):
                        continue
                    out.setdefault(row["calendar_key"], {"profile": None, "lifecycle": "annual", "fix_floor": None, "fix_ceiling": None})
                    out[row["calendar_key"]].update({"establishment_share": share, "initial_value_basis": row.get("basis"),
                                                     "initial_value_source": row.get("source")})
        _VALUE_AGE_CACHE = out
    return _VALUE_AGE_CACHE


_AGE = _DATA_DIR / "crop_age.json"
_AGE_CACHE: Dict[str, Any] | None = None


def get_crop_ages() -> Dict[str, Any]:
    """Per-parcel perennial age/status screening evidence keyed by ALG_ID.

    Numeric age is present only where the evidence supports an onset estimate or an
    observation lower bound. A 1985-1993 epoch composite is not treated as a 1985 observation.
    """
    global _AGE_CACHE
    if _AGE_CACHE is None:
        _AGE_CACHE = json.load(open(_AGE, encoding="utf-8")) if _AGE.exists() else {}
    return _AGE_CACHE


_VALUE_FIX = _DATA_DIR / "crop_value_fix.json"
_VALUE_FIX_CACHE: Dict[str, Any] | None = None


def get_crop_value_fix() -> Dict[str, Any]:
    """Per-parcel age-collapsed standing-asset fraction `fix`, keyed by ALG_ID (from crop_value_fix.json,
    built by _compute_value.py). The [fix_floor, fix_ceiling] band in crop_value_age.csv was an error bar
    ONLY because tree age was unknown; with the satellite age it collapses to a POINT (float) for a mature
    or precisely-dated plant, or a narrowed [lo,hi] band for the few that can't (lower-bound + declining
    crop). `value_conf`: 'sourced' | 'proxy' | 'none'."""
    global _VALUE_FIX_CACHE
    if _VALUE_FIX_CACHE is None:
        _VALUE_FIX_CACHE = json.load(open(_VALUE_FIX, encoding="utf-8")) if _VALUE_FIX.exists() else {}
    return _VALUE_FIX_CACHE


def get_crop_parcels(
    bbox: str, limit: int = _MAX_FEATURES, target_date: str | None = None,
    county: str | None = None,
) -> Dict[str, Any]:
    """Read FSAID parcels within bbox and return GeoJSON.

    bbox: "minx,miny,maxx,maxy" (lon/lat, WGS84)
    If the count exceeds limit, return {"tooMany": True, "count": N} without building
    geometry (saves work).
    """
    import shapely
    from shapely.geometry import mapping
    from pyogrio.raw import read as raw_read

    try:
        minx, miny, maxx, maxy = (float(v) for v in bbox.split(","))
    except Exception:
        raise ValueError("bbox must be 'minx,miny,maxx,maxy'")
    if not (-180 <= minx < maxx <= 180 and -90 <= miny < maxy <= 90):
        raise ValueError("bbox coordinates/order are invalid")
    if (maxx - minx) * (maxy - miny) > 4.0:
        raise ValueError("bbox is too large; zoom in before loading parcels")
    try:
        limit = max(1, min(int(limit), _MAX_FEATURES))
    except (TypeError, ValueError):
        raise ValueError("limit must be an integer")

    selected = select_source(target_date)
    native_fields = [selected.field_map[name] for name in _PROPS]
    meta, _crs, geom_wkb, fields = raw_read(
        str(selected.path), columns=native_fields, bbox=(minx, miny, maxx, maxy)
    )
    if county is not None:
        from Agents.FSAID_Source_Registry import county_name_key
        import numpy as np
        wanted = county_name_key(county)
        if not wanted:
            raise ValueError("county must be a nonempty county name")
        county_column = list(meta["fields"]).index(selected.field_map["COUNTY"])
        keep = np.array([county_name_key(value) == wanted for value in fields[county_column]], dtype=bool)
        geom_wkb = geom_wkb[keep]
        fields = [values[keep] for values in fields]
    total = len(geom_wkb)
    if total > limit:
        return {"type": "FeatureCollection", "features": [],
                "tooMany": True, "count": total,
                "meta": {**selected.metadata(), "source": f"FDACS {selected.version}",
                         "max_features": _MAX_FEATURES}}

    fnames = list(meta["fields"])
    col = {
        canonical: fnames.index(selected.field_map[canonical])
        for canonical in _PROPS if selected.field_map[canonical] in fnames
    }

    features = []
    for i, wkb in enumerate(geom_wkb):
        if wkb is None:
            continue
        geom = shapely.from_wkb(bytes(wkb))
        if geom.is_empty:
            continue
        props = {}
        for name, idx in col.items():
            v = fields[idx][i]
            props[name] = v.item() if hasattr(v, "item") else v
        if "cal_key" in props:
            from Agents.Crop_Key_Fallback import resolve_cal_key
            props["cal_key"] = resolve_cal_key(props.get("Crop"), props.get("cal_key"))
        props["FSAID_VERSION"] = selected.version
        props["FSAID_BASE_YEAR"] = selected.base_year
        age = (
            get_crop_ages().get(str(props.get("ALG_ID")))
            if selected.derived_evidence_compatible else None
        )
        if age:
            props["age"] = age.get("disp")
            props["age_conf"] = age.get("conf")
            props["age_min"] = age.get("min")
            props["age_kind"] = age.get("age_kind")
            props["age_standing"] = age.get("standing_status")
            props["age_observation"] = age.get("observation_window")
            props["age_dataset_limited"] = age.get("dataset_limited")
            props["age_confidence_basis"] = age.get("confidence_basis")
        vf = (
            get_crop_value_fix().get(str(props.get("ALG_ID")))
            if selected.derived_evidence_compatible else None
        )
        if vf and vf.get("fix") is not None:
            props["v_fix"] = vf.get("fix")          # float (age-collapsed point) or [lo,hi] (residual band)
            props["v_conf"] = vf.get("value_conf")  # 'sourced' | 'proxy'
        features.append({
            "type": "Feature",
            "geometry": mapping(geom),
            "properties": props,
        })

    return {"type": "FeatureCollection", "features": features, "count": len(features),
            "meta": {**selected.metadata(), "source": f"FDACS {selected.version}",
                     "age_schema": "evidence-v2" if selected.derived_evidence_compatible else None,
                     "max_features": _MAX_FEATURES}}
