"""Canonical, evidence-oriented schema for the perennial satellite screening layer.

The schema intentionally separates what was observed from what is inferred. In
particular, a green 1985-1993 epoch composite is *not* an observation in 1985 and
therefore cannot establish a >=41-year plant age.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List


HERE = Path(__file__).resolve().parent
DATA_DIR = HERE.parent
AGES_CSV = HERE / "ages.csv"
AGE_JSON = DATA_DIR / "crop_age.json"
CONFIDENCE_BASIS = "heuristic screening confidence; not calibrated classification accuracy"


CLASS_MAP = {
    "mature_pre1985": "green_epoch_1985_1993",
    "established_year": "greening_onset_year",
    "not_orchard_cdl": "cdl_nonwoody_recent_inconclusive",
    "established_naip": "orchard_observed_naip",
    "established_cdl": "orchard_observed_cdl",
    "mature_cdl": "orchard_present_at_cdl_start",
    "not_vegetated_now": "low_vegetation_epoch_2018_2024",
    "established_nir": "orchard_observed_nir",
    "converted_recent": "recent_conversion_screen",
    "not_orchard_now": "non_orchard_recent_imagery",
    "orchard_removed": "possible_orchard_removed_recent",
    "not_orchard_visual": "non_orchard_visual_review",
    "established_visual": "orchard_observed_visual",
    "not_orchard_naip": "non_orchard_naip_review",
}

LOW_AGE_CONFIDENCE = {
    "green_epoch_1985_1993",
    "cdl_nonwoody_recent_inconclusive",
    "uncertain",
    "no_data",
}
NO_STANDING_SCREEN = {
    "low_vegetation_epoch_2018_2024",
    "non_orchard_recent_imagery",
    "non_orchard_naip_review",
    "non_orchard_visual_review",
    "possible_orchard_removed_recent",
}
STANDING_LOWER_BOUND = {
    "orchard_observed_naip",
    "orchard_observed_cdl",
    "orchard_present_at_cdl_start",
    "orchard_observed_nir",
    "orchard_observed_visual",
}


def _number(value: Any):
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else number


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().casefold() in {"true", "1", "yes", "y"}


def canonicalize_row(source: Dict[str, Any]) -> Dict[str, Any]:
    row = dict(source)
    original_class = str(row.get("legacy_cls") or row.get("cls") or "uncertain")
    canonical_class = CLASS_MAP.get(str(row.get("cls") or ""), str(row.get("cls") or "uncertain"))
    row["legacy_cls"] = original_class
    row["cls"] = canonical_class
    row["age_min"] = _number(row.get("age_min"))
    row["age_est"] = _number(row.get("age_est"))

    if canonical_class == "green_epoch_1985_1993":
        row["age_min"] = None
        row["age_est"] = None
        row["age_display"] = "green signal observed in 1985-1993 epoch; establishment year unknown"
        row["age_kind"] = "unknown"
        row["standing_status"] = "standing_screen" if "standing" in str(row.get("method", "")) else "uncertain"
        row["observation_window"] = "1985-1993 Landsat composite; recent NAIP check where noted"
        row["method"] = (
            "1985-1993 epoch green signal; repeated recent NAIP texture indicates standing structure"
            if "standing" in str(source.get("method", "")).casefold()
            else "1985-1993 epoch green signal; establishment year unknown"
        )
    elif canonical_class == "greening_onset_year":
        row["age_kind"] = "estimated_onset"
        row["standing_status"] = "standing_screen"
        row["observation_window"] = "annual Landsat trajectory through 2025"
        row["age_display"] = str(row.get("age_display") or "").replace("planted ~", "sustained greening detected ~")
    elif canonical_class == "cdl_nonwoody_recent_inconclusive":
        # A polygon modal CDL class is insufficient to prove that all orchard structure is absent.
        row["age_min"] = None
        row["age_est"] = None
        row["age_display"] = "recent CDL modal class is non-woody; orchard status and age remain uncertain"
        row["age_kind"] = "unknown"
        row["standing_status"] = "uncertain"
        row["observation_window"] = "USDA CDL 2019-2024"
    elif canonical_class in STANDING_LOWER_BOUND:
        row["age_kind"] = "lower_bound"
        row["standing_status"] = "standing_screen"
        row["observation_window"] = {
            "orchard_observed_cdl": "USDA CDL 2008-2024",
            "orchard_present_at_cdl_start": "USDA CDL from 2008",
            "orchard_observed_naip": "USDA NAIP 2004-2023",
            "orchard_observed_nir": "USDA NAIP NIR-era imagery",
            "orchard_observed_visual": "manual imagery review",
            "recent_conversion_screen": "multi-source conversion screen",
        }.get(canonical_class, "source-specific observation window")
    elif canonical_class == "recent_conversion_screen":
        row["age_kind"] = "estimated_range"
        row["standing_status"] = "standing_screen"
        row["observation_window"] = "multi-source conversion screen"
    elif canonical_class in NO_STANDING_SCREEN:
        row["age_min"] = None
        row["age_est"] = None
        row["age_kind"] = "not_applicable"
        row["standing_status"] = "no_standing_screen"
        row["observation_window"] = {
            "low_vegetation_epoch_2018_2024": "Landsat composite 2018-2024",
            "non_orchard_naip_review": "USDA NAIP 2004-2023",
            "possible_orchard_removed_recent": "recent NAIP texture series",
        }.get(canonical_class, "recent imagery review")
        if canonical_class == "low_vegetation_epoch_2018_2024":
            row["age_display"] = "low vegetation in 2018-2024 Landsat composite; no-standing-canopy screening flag"
            row["method"] = (
                "Landsat 2018-2024 composite: low-vegetation no-standing-canopy screening flag"
            )
        elif canonical_class == "non_orchard_recent_imagery":
            row["method"] = "recent imagery: non-orchard/no-standing-canopy screening evidence"
        elif canonical_class == "non_orchard_naip_review":
            row["method"] = "NAIP review: non-orchard/no-standing-canopy screening evidence"
        elif canonical_class == "non_orchard_visual_review":
            row["method"] = "visual review: non-orchard/no-standing-canopy screening evidence"
        elif canonical_class == "possible_orchard_removed_recent":
            row["method"] = "recent imagery series: possible orchard-removal screening evidence"
    else:
        row["age_kind"] = row.get("age_kind") or ("unknown" if row["age_est"] is None else "estimated_onset")
        row["standing_status"] = row.get("standing_status") or "uncertain"
        row["observation_window"] = row.get("observation_window") or "source-specific"

    row["dataset_limited"] = row["age_kind"] in {"lower_bound", "unknown"}
    row["confidence"] = "low" if canonical_class in LOW_AGE_CONFIDENCE else "medium"
    row["confidence_basis"] = CONFIDENCE_BASIS
    return row


def write_age_outputs(rows: Iterable[Dict[str, Any]], ages_csv: Path = AGES_CSV,
                      age_json: Path = AGE_JSON) -> List[Dict[str, Any]]:
    normalized = [canonicalize_row(row) for row in rows]
    if not normalized:
        raise ValueError("cannot write an empty age table")
    preferred = [
        "pid", "crop", "county", "acres", "a", "b", "c", "age_min", "age_est",
        "age_display", "cls", "legacy_cls", "age_kind", "standing_status",
        "observation_window", "dataset_limited", "confidence", "confidence_basis", "method",
    ]
    all_keys = dict.fromkeys(key for row in normalized for key in row)
    extra = [key for key in all_keys if key not in preferred]
    fields = [key for key in preferred if any(key in row for row in normalized)] + extra
    with open(ages_csv, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(normalized)

    payload = {
        str(row["pid"]): {
            "disp": row.get("age_display"),
            "min": row.get("age_min"),
            "est": row.get("age_est"),
            "cls": row.get("cls"),
            "legacy_cls": row.get("legacy_cls"),
            "conf": row.get("confidence"),
            "confidence_basis": row.get("confidence_basis"),
            "age_kind": row.get("age_kind"),
            "standing_status": row.get("standing_status"),
            "observation_window": row.get("observation_window"),
            "dataset_limited": _bool(row.get("dataset_limited")),
        }
        for row in normalized
    }
    with open(age_json, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
    return normalized
