"""Versioned FSAID selection with disclosed temporal gap filling."""
from __future__ import annotations

import contextvars
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Mapping


DATA_DIR = Path(__file__).resolve().parent.parent / "Florida_Agriculture"
REGISTRY_PATH = DATA_DIR / "fsaid_source_registry.json"
_ACTIVE_SOURCE: contextvars.ContextVar["FSAIDSelection | None"] = contextvars.ContextVar(
    "active_fsaid_source", default=None
)


@dataclass(frozen=True)
class FSAIDSelection:
    source_id: str
    version: str
    base_year: int
    path: Path
    field_map: Mapping[str, str]
    target_date: str | None
    selection_reason: str
    strict_prior_satisfied: bool
    derived_evidence_compatible: bool

    def metadata(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "version": self.version,
            "base_year": self.base_year,
            "artifact": self.path.name,
            "target_date": self.target_date,
            "selection_policy": "prior_base_year_with_earliest_fallback",
            "temporal_imputation": ("backward_substitution" if self.target_date and int(self.target_date[:4]) < self.base_year else "carry_forward" if self.target_date and int(self.target_date[:4]) > self.base_year else "same_base_year" if self.target_date else "unspecified"),
            "historical_observation_for_target_date": False,
            "selection_reason": self.selection_reason,
            "strict_prior_satisfied": self.strict_prior_satisfied,
            "derived_evidence_compatible": self.derived_evidence_compatible,
            "base_year_age": (int(self.target_date[:4]) - self.base_year) if self.target_date else None,
            "temporal_basis": "historical_reconstruction_by_base_year_not_release_date",
        }


def county_name_key(value: Any) -> str:
    """Match source labels such as StLucie with display labels such as St. Lucie."""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\s+county$", "", str(value).strip().lower()))


def _registry() -> dict[str, Any]:
    with REGISTRY_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def _specs() -> list[dict[str, Any]]:
    return sorted(_registry()["sources"], key=lambda item: int(item["base_year"]))


def _parse_date(value: Any) -> date | None:
    if value is None:
        return None
    text = str(value).strip()
    try:
        if re.fullmatch(r"\d{4}", text):
            return date(int(text), 7, 1)
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except (TypeError, ValueError):
        return None


def infer_question_timeline(
    messages: Iterable[Mapping[str, Any]], map_state: Mapping[str, Any] | None = None
) -> tuple[date | None, str | None]:
    """Use the latest user turn; old conversation dates must not silently control a new question."""
    latest = ""
    for message in messages:
        if message.get("role") == "user":
            content = message.get("content", "")
            latest = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    explicit = re.findall(r"(?<!\d)((?:19|20)\d{2})-(\d{2})-(\d{2})(?!\d)", latest)
    if explicit:
        year, month, day = explicit[-1]
        try:
            return date(int(year), int(month), int(day)), "latest_user_explicit_date"
        except ValueError:
            pass
    years = re.findall(r"(?<![A-Za-z0-9])((?:19|20)\d{2})(?:\s*年)?(?!\d)", latest)
    if years:
        return date(int(years[-1]), 7, 1), "latest_user_explicit_year"
    if re.search(r"\bmilton\b|米尔顿", latest, flags=re.IGNORECASE):
        return date(2024, 10, 9), "named_event_hurricane_milton"
    mapped = _parse_date((map_state or {}).get("date"))
    if mapped:
        return mapped, "map_scenario_date"
    return None, None


def infer_explicit_version(messages: Iterable[Mapping[str, Any]]) -> str | None:
    latest = ""
    for message in messages:
        if message.get("role") == "user":
            latest = str(message.get("content", ""))
    # Accept the common transposition "FASID" as well as the official "FSAID".
    match = re.search(r"\b(?:FSAID|FASID)\s*(\d{1,2}|[IVX]+)\b", latest, flags=re.IGNORECASE)
    if not match:
        return None
    token = match.group(1).upper()
    for spec in _specs():
        if token in {str(spec['id']).removeprefix('fsaid').upper(), str(spec['version']).split()[-1].upper()}:
            return str(spec['id'])
    raise ValueError(f"FSAID version {token} is not installed")


def _selection(spec: Mapping[str, Any], target: date | None, reason: str, satisfied: bool) -> FSAIDSelection:
    return FSAIDSelection(
        source_id=str(spec["id"]), version=str(spec["version"]),
        base_year=int(spec["base_year"]), path=DATA_DIR / str(spec["artifact"]),
        field_map=dict(spec["field_map"]), target_date=target.isoformat() if target else None,
        selection_reason=reason, strict_prior_satisfied=satisfied,
        derived_evidence_compatible=bool(spec.get("derived_evidence_compatible", False)),
    )


def select_source(target_date: Any = None, explicit_version: str | None = None) -> FSAIDSelection:
    specs = _specs()
    target = _parse_date(target_date)
    if target_date is not None and target is None:
        raise ValueError(f"invalid target_date: {target_date!r}; expected YYYY or ISO date")
    if explicit_version:
        chosen = next((spec for spec in specs if spec["id"] == explicit_version), None)
        if chosen is None:
            raise ValueError(f"unknown FSAID source: {explicit_version}")
        return _selection(chosen, target, "explicit_source_version_request", target is None or int(chosen["base_year"]) < target.year)
    if target is None:
        return _selection(specs[-1], None, "no_timeline_use_latest_available", True)
    eligible = [spec for spec in specs if int(spec["base_year"]) < target.year]
    if eligible:
        chosen = eligible[-1]
        return _selection(
            chosen, target,
            f"latest FSAID base year strictly before target year {target.year}", True,
        )
    return _selection(
        specs[0], target,
        f"earliest available base year {specs[0]['base_year']} used as proxy for target year {target.year}",
        False,
    )


def select_for_question(messages, map_state=None) -> FSAIDSelection:
    target, timeline_reason = infer_question_timeline(messages, map_state)
    explicit = infer_explicit_version(messages)
    selected = select_source(target, explicit)
    if timeline_reason and not explicit:
        return FSAIDSelection(
            **{**selected.__dict__, "selection_reason": f"{selected.selection_reason}; timeline={timeline_reason}"}
        )
    return selected


def active_source() -> FSAIDSelection:
    selected = _ACTIVE_SOURCE.get()
    return selected if selected is not None else select_source()


def activate_source(selection: FSAIDSelection):
    return _ACTIVE_SOURCE.set(selection)


def reset_source(token) -> None:
    _ACTIVE_SOURCE.reset(token)
