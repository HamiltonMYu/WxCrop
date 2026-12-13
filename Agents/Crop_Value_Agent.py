"""Deterministic parcel Value-at-Risk service for crop-damage synthesis.

The service keeps valuation separate from biological damage judgment. It gives
caller-supplied values priority, otherwise resolves a crop-specific or coarse
calendar-key value and scales it by parcel acres.

The public result uses one economic value basis only. Insurance constructs such
as RMA liability, coverage level, deductible, and indemnity are deliberately
excluded; validation code may derive an RMA-aligned basis after the Agent run.
"""
from __future__ import annotations

import csv
import math
import re
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Mapping


_ROOT = Path(__file__).resolve().parent.parent
_DATA_DIR = _ROOT / "Florida_Agriculture"
_VALUE_FILE = _DATA_DIR / "crop_economic_value.csv"
_VALUE_AGE_FILE = _DATA_DIR / "crop_value_age.csv"


def _norm(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


def _number(value: Any, *, field: str, required: bool = False) -> float | None:
    if value in (None, ""):
        if required:
            raise ValueError(f"{field} is required")
        return None
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a number") from exc
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return result


@lru_cache(maxsize=1)
def load_economic_value_registry() -> Dict[str, Any]:
    """Load and validate the versioned CSV registry."""
    rows = []
    crop_index: Dict[str, Dict[str, Any]] = {}
    cal_key_index: Dict[str, Dict[str, Any]] = {}
    with _VALUE_FILE.open(newline="", encoding="utf-8") as handle:
        for line_number, raw in enumerate(csv.DictReader(handle), start=2):
            row = dict(raw)
            key = str(row.get("lookup_key") or "").strip()
            level = str(row.get("lookup_level") or "").strip()
            if not key or level not in {"crop", "cal_key"}:
                raise ValueError(f"invalid economic-value row {line_number}")
            for field in (
                "seasonal_value_usd_per_acre",
                "asset_value_low_usd_per_acre",
                "asset_value_central_usd_per_acre",
                "asset_value_high_usd_per_acre",
            ):
                row[field] = _number(row.get(field), field=f"row {line_number} {field}")
            values = [
                row["asset_value_low_usd_per_acre"],
                row["asset_value_central_usd_per_acre"],
                row["asset_value_high_usd_per_acre"],
            ]
            present = [value for value in values if value is not None]
            if present and len(present) != 3:
                raise ValueError(f"row {line_number} must provide all three asset values")
            if present and not values[0] <= values[1] <= values[2]:
                raise ValueError(f"row {line_number} asset values must be ordered")
            row["valuation_year"] = int(row["valuation_year"]) if row.get("valuation_year") else None
            index = crop_index if level == "crop" else cal_key_index
            normalized = _norm(key)
            if normalized in index:
                raise ValueError(f"duplicate {level} economic-value key: {key}")
            index[normalized] = row
            rows.append(row)
    return {
        "schema_version": "crop-economic-value/v1",
        "rows": rows,
        "crop_index": crop_index,
        "cal_key_index": cal_key_index,
    }


@lru_cache(maxsize=1)
def _load_value_age_rows() -> Dict[str, Dict[str, Any]]:
    rows: Dict[str, Dict[str, Any]] = {}
    with _VALUE_AGE_FILE.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows[_norm(row.get("cal_key"))] = dict(row)
    return rows


def _resolve_record(parcel: Mapping[str, Any]) -> tuple[Dict[str, Any] | None, str | None]:
    registry = load_economic_value_registry()
    crop = parcel.get("crop") or parcel.get("Crop")
    cal_key = parcel.get("cal_key") or parcel.get("crop_group") or parcel.get("CROP2023")
    record = registry["crop_index"].get(_norm(crop))
    if record is not None:
        return record, "crop"
    record = registry["cal_key_index"].get(_norm(cal_key))
    return (record, "cal_key") if record is not None else (None, None)


def _parcel_acres(parcel: Mapping[str, Any]) -> tuple[float | None, str | None]:
    for field in ("acres", "area_acres", "ACRES2023"):
        if parcel.get(field) not in (None, ""):
            return _number(parcel[field], field=field), field
    return None, None


def _central_fix(value: Any) -> float | None:
    if isinstance(value, (list, tuple)):
        usable = [_number(item, field="v_fix") for item in value]
        usable = [item for item in usable if item is not None]
        return sum(usable) / len(usable) if usable else None
    return _number(value, field="v_fix")


def _optional_source_number(value: Any) -> float | None:
    """Parse old value-age fields, where MISSING/N/A are legitimate markers."""
    try:
        return _number(value, field="value_age_parameter")
    except ValueError:
        return None


def _asset_value_per_acre(
    parcel: Mapping[str, Any], record: Mapping[str, Any],
) -> tuple[float | None, str]:
    central = record.get("asset_value_central_usd_per_acre")
    low = record.get("asset_value_low_usd_per_acre")
    high = record.get("asset_value_high_usd_per_acre")
    if central is None:
        return None, "missing"
    standing_status = _norm(
        parcel.get("standing_status") or parcel.get("age_standing")
    )
    if standing_status == "nostandingscreen":
        return 0.0, "no_standing_biological_asset"
    fix = _central_fix(parcel.get("v_fix"))
    if fix is None or low == high:
        return float(central), "registry_central"
    age_rows = _load_value_age_rows()
    crop = parcel.get("crop") or parcel.get("Crop")
    cal_key = parcel.get("cal_key") or parcel.get("crop_group")
    age_row = age_rows.get(_norm(crop)) or age_rows.get(_norm(cal_key))
    if age_row is None:
        return float(central), "registry_central_no_age_profile"
    floor = _optional_source_number(age_row.get("fix_floor"))
    ceiling = _optional_source_number(age_row.get("fix_ceiling"))
    if floor is None or ceiling is None or ceiling <= floor:
        return float(central), "registry_central_no_age_range"
    position = max(0.0, min(1.0, (fix - floor) / (ceiling - floor)))
    return float(low + position * (high - low)), "v_fix_age_interpolation"


def _user_value_present(parcel: Mapping[str, Any]) -> bool:
    return any(
        parcel.get(field) is not None
        for field in (
            "value_at_risk_usd",
            "seasonal_value_at_risk_usd",
            "asset_value_at_risk_usd",
        )
    )


def enrich_parcel_value_at_risk(parcel: Mapping[str, Any]) -> Dict[str, Any]:
    """Return a parcel copy with split crop/plant dollar values when supported."""
    enriched = dict(parcel)
    if _user_value_present(enriched):
        seasonal = _number(
            enriched.get("seasonal_value_at_risk_usd"),
            field="seasonal_value_at_risk_usd",
        )
        asset = _number(
            enriched.get("asset_value_at_risk_usd"), field="asset_value_at_risk_usd",
        )
        total = _number(enriched.get("value_at_risk_usd"), field="value_at_risk_usd")
        if seasonal is not None and asset is not None and total is None:
            enriched["value_at_risk_usd"] = seasonal + asset
        enriched["valuation"] = {
            "status": "user_provided",
            "automatic_value_applied": False,
            "warning": "Caller values override the statewide economic-value registry.",
        }
        return enriched

    record, lookup_level = _resolve_record(enriched)
    acres, acreage_field = _parcel_acres(enriched)
    if record is not None and not enriched.get("lifecycle") and record.get("lifecycle"):
        enriched["lifecycle"] = record["lifecycle"]
    if record is None or record.get("evidence_status") == "missing":
        enriched["valuation"] = {
            "status": "missing",
            "automatic_value_applied": False,
            "lookup_key": record.get("lookup_key") if record else None,
            "warning": "No defensible automatic dollar value is available; biological damage only.",
        }
        return enriched
    if acres is None:
        enriched["valuation"] = {
            "status": "missing_acreage",
            "automatic_value_applied": False,
            "lookup_key": record["lookup_key"],
            "warning": "Parcel acreage is required to convert dollars per acre into value at risk.",
        }
        return enriched

    seasonal_per_acre = record.get("seasonal_value_usd_per_acre")
    asset_per_acre, asset_method = _asset_value_per_acre(enriched, record)
    if seasonal_per_acre is None and asset_per_acre is None:
        enriched["valuation"] = {
            "status": "missing",
            "automatic_value_applied": False,
            "lookup_key": record["lookup_key"],
            "warning": "The registry row has no usable dollar values.",
        }
        return enriched

    seasonal_value = acres * float(seasonal_per_acre or 0.0)
    asset_value = acres * float(asset_per_acre or 0.0)
    enriched.update({
        "seasonal_value_at_risk_usd": seasonal_value,
        "asset_value_at_risk_usd": asset_value,
        "value_at_risk_usd": seasonal_value + asset_value,
    })
    enriched["valuation"] = {
        "status": record["evidence_status"],
        "automatic_value_applied": True,
        "registry_schema": load_economic_value_registry()["schema_version"],
        "lookup_key": record["lookup_key"],
        "lookup_level": lookup_level,
        "acreage": acres,
        "acreage_field": acreage_field,
        "seasonal_value_usd_per_acre": seasonal_per_acre,
        "asset_value_usd_per_acre": asset_per_acre,
        "asset_value_method": asset_method,
        "valuation_year": record.get("valuation_year"),
        "seasonal_basis": record.get("seasonal_basis"),
        "asset_basis": record.get("asset_basis"),
        "source_name": record.get("source_name"),
        "source_url": record.get("source_url"),
        "notes": record.get("notes"),
    }
    return enriched


def build_financial_result(
    parcel: Mapping[str, Any], damage_draft: Mapping[str, Any], *, case_status: str,
    case_id: str | None = None, parcel_id: str | None = None,
    damage_draft_id: str | None = None, review_id: str | None = None,
    revision: int = 1,
) -> Dict[str, Any]:
    """Apply accepted biological fractions to the Agent's economic Value-at-Risk.

    This default result never emits an insurance- or RMA-liability-adjusted value
    basis. Such bridges are validation-only transformations performed downstream.
    """
    base = {
        "schema_version": "financial-result/v1",
        "artifact_id": f"financial_result_{uuid.uuid4().hex}",
        "case_id": case_id,
        "parcel_id": parcel_id or parcel.get("parcel_id") or parcel.get("ALG_ID"),
        "damage_draft_id": damage_draft_id or damage_draft.get("draft_id"),
        "review_id": review_id,
        "revision": int(revision),
        "produced_at": datetime.now(timezone.utc).isoformat(),
        "metric": "estimated_crop_loss_usd",
        "unit": "USD",
        "status": case_status,
        "accepted": False,
        "monetary_available": False,
        "estimated_loss_usd": {"lower": None, "central": None, "upper": None},
        "component_loss_usd": {
            "seasonal": {"lower": None, "central": None, "upper": None},
            "asset": {"lower": None, "central": None, "upper": None},
        },
        "calculation_mode": "not_calculated",
        "value_at_risk_usd": {
            "seasonal": parcel.get("seasonal_value_at_risk_usd"),
            "asset": parcel.get("asset_value_at_risk_usd"),
            "total": parcel.get("value_at_risk_usd"),
        },
        "damage_fractions": {
            "seasonal": damage_draft.get("seasonal_damage"),
            "asset": damage_draft.get("asset_damage"),
            "effective": None,
        },
        "valuation": parcel.get("valuation"),
    }
    if case_status != "accepted":
        return base

    lifecycle = _norm(parcel.get("lifecycle"))
    seasonal_value = _number(
        parcel.get("seasonal_value_at_risk_usd"), field="seasonal_value_at_risk_usd",
    )
    asset_value = _number(
        parcel.get("asset_value_at_risk_usd"), field="asset_value_at_risk_usd",
    )
    total_value = _number(parcel.get("value_at_risk_usd"), field="value_at_risk_usd")
    calculation_mode = "split_value"
    if lifecycle in {"annual", "annualmixed", "annual/mixed"} and seasonal_value is None:
        seasonal_value, asset_value = total_value, 0.0
        calculation_mode = "annual_total"
    if seasonal_value is None or asset_value is None:
        standing_fraction = _number(
            parcel.get("standing_asset_fraction"), field="standing_asset_fraction",
        )
        seasonal_progress = _number(
            parcel.get("seasonal_progress"), field="seasonal_progress",
        )
        if (
            total_value is not None and standing_fraction is not None
            and seasonal_progress is not None and 0 <= standing_fraction <= 1
            and 0 <= seasonal_progress <= 1
        ):
            denominator = standing_fraction + (1 - standing_fraction) * seasonal_progress
            if denominator > 0:
                asset_value = total_value * standing_fraction / denominator
                seasonal_value = total_value * (1 - standing_fraction) * seasonal_progress / denominator
                calculation_mode = "derived_split_value"
    if seasonal_value is None or asset_value is None:
        base["status"] = "valuation_unavailable"
        base["accepted"] = True
        base["calculation_mode"] = "damage_only"
        return base
    if lifecycle in {"annual", "annualmixed", "annual/mixed"} and abs(asset_value) > 1e-9:
        raise ValueError("annual crops cannot have standing perennial-asset value")

    seasonal_damage = dict(damage_draft.get("seasonal_damage") or {})
    asset_damage = dict(damage_draft.get("asset_damage") or {})
    component = {"seasonal": {}, "asset": {}}
    total_loss: Dict[str, float] = {}
    effective: Dict[str, float] = {}
    total_value = seasonal_value + asset_value
    for key in ("lower", "central", "upper"):
        seasonal_fraction = float(seasonal_damage[key])
        asset_fraction = float(asset_damage[key])
        if not 0 <= seasonal_fraction <= 1 or not 0 <= asset_fraction <= 1:
            raise ValueError("accepted damage fractions must be between zero and one")
        component["seasonal"][key] = seasonal_value * seasonal_fraction
        component["asset"][key] = asset_value * asset_fraction
        total_loss[key] = component["seasonal"][key] + component["asset"][key]
        effective[key] = total_loss[key] / total_value if total_value > 0 else 0.0
    if not total_loss["lower"] <= total_loss["central"] <= total_loss["upper"]:
        raise ValueError("computed financial interval is not ordered")

    base.update({
        "status": "accepted",
        "accepted": True,
        "monetary_available": True,
        "estimated_loss_usd": total_loss,
        "component_loss_usd": component,
        "calculation_mode": calculation_mode,
        "value_at_risk_usd": {
            "seasonal": seasonal_value,
            "asset": asset_value,
            "total": total_value,
        },
    })
    base["damage_fractions"]["effective"] = effective
    return base


def build_case_financial_result(case_state, *, trace: Any = None) -> Dict[str, Any]:
    """Run and register the versioned deterministic economic-loss role."""
    if case_state.status != "accepted":
        raise ValueError("economic valuation requires an accepted scientific review")
    if case_state.damage_draft is None or not case_state.review_decisions:
        raise ValueError("accepted damage draft and review decision are required")
    if case_state.review_decisions[-1].get("outcome") != "accepted":
        raise ValueError("latest scientific review decision is not accepted")
    case_state.start_role("economic_loss")
    if trace is not None:
        trace.append(
            "role_run_started", "economic_loss", case_id=case_state.case_id,
            damage_draft_id=case_state.damage_draft.get("draft_id"),
        )
    try:
        result = build_financial_result(
            case_state.parcel,
            case_state.damage_draft,
            case_status="accepted",
            case_id=case_state.case_id,
            parcel_id=case_state.parcel_id,
            damage_draft_id=case_state.damage_draft.get("draft_id"),
            review_id=case_state.review_decisions[-1].get("review_id"),
            revision=case_state.next_artifact_revision("economic_loss"),
        )
        case_state.set_financial_result(result)
        if trace is not None:
            trace.append(
                "role_run_completed", "economic_loss",
                artifact_id=result["artifact_id"], status=result["status"],
            )
        return result
    except Exception as exc:
        case_state.fail_role("economic_loss", str(exc))
        raise


def get_economic_value_registry() -> Dict[str, Any]:
    """Public API payload without internal indexes."""
    registry = load_economic_value_registry()
    return {"schema_version": registry["schema_version"], "rows": registry["rows"]}


__all__ = [
    "build_case_financial_result", "build_financial_result", "enrich_parcel_value_at_risk",
    "get_economic_value_registry", "load_economic_value_registry",
]
