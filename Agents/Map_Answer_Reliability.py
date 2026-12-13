"""Deterministic reliability controls for answers about interactive-map data.

The implementation adapts three research ideas to a local, typed data agent:

* SAFE (arXiv:2403.18802): verify atomic claims, but use exact local value
  lineage instead of an LLM and web searches.
* METAL (arXiv:2312.06056): test metamorphic relations, but use deterministic
  domain invariants rather than LLM-generated perturbations.
* TrustSQL (arXiv:2403.15879): score correct abstention and penalize risky wrong
  answers.  Map-specific diagnostic rates are reported alongside RS(c).

This module deliberately contains no model or network calls.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, Sequence


PAPER_METHODS = {
    "atomic_claim_lineage": "SAFE, arXiv:2403.18802",
    "metamorphic_invariants": "METAL, arXiv:2312.06056",
    "risk_score": "TrustSQL, arXiv:2403.15879",
}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _check(checks: List[Dict[str, Any]], name: str, passed: bool, detail: str, path: str) -> None:
    checks.append({"name": name, "passed": bool(passed), "severity": "error", "path": path, "detail": detail})


def _walk_invariants(value: Any, path: str, checks: List[Dict[str, Any]]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}/{key}" if path else f"/{key}"
            if _is_number(child):
                lowered = key.casefold()
                is_nonnegative = (
                    lowered in {"acres", "parcels", "parcel_count", "matched_parcels", "count", "matched_entities", "returned_entities"}
                    or lowered.endswith("_acres")
                    or lowered.endswith("_count")
                )
                if is_nonnegative:
                    _check(checks, "nonnegative_measure", float(child) >= 0, f"{key} must be nonnegative", child_path)
                if lowered.startswith("share_") or lowered.endswith("_fraction"):
                    _check(checks, "fraction_bounds", 0 <= float(child) <= 1, f"{key} must be in [0, 1]", child_path)
                if lowered.endswith("_pct") or lowered.endswith("_percentage"):
                    _check(checks, "percentage_bounds", 0 <= float(child) <= 100, f"{key} must be in [0, 100]", child_path)

        percentile_keys = ("p90_hcii", "p95_hcii", "max_hcii")
        present = [key for key in percentile_keys if _is_number(value.get(key))]
        if len(present) >= 2:
            sequence = [float(value[key]) for key in percentile_keys if key in present]
            _check(checks, "hcii_percentile_order", sequence == sorted(sequence), "Expected p90_hcii <= p95_hcii <= max_hcii", path or "/")

        thresholds = (
            "share_cells_hcii_ge_7", "share_cells_hcii_ge_10", "share_cells_hcii_ge_13",
        )
        present_thresholds = [key for key in thresholds if _is_number(value.get(key))]
        if len(present_thresholds) >= 2:
            sequence = [float(value[key]) for key in thresholds if key in present_thresholds]
            _check(checks, "hcii_threshold_monotonicity", sequence == sorted(sequence, reverse=True), "Coverage must not increase as the HCII threshold rises", path or "/")

        for key, child in value.items():
            _walk_invariants(child, f"{path}/{key}" if path else f"/{key}", checks)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _walk_invariants(child, f"{path}/{index}" if path else f"/{index}", checks)


def _ranking_invariants(payload: Mapping[str, Any], checks: List[Dict[str, Any]]) -> None:
    rankings = payload.get("rankings")
    if not isinstance(rankings, list):
        return
    for index, ranking in enumerate(rankings):
        if not isinstance(ranking, dict):
            continue
        base = f"/rankings/{index}"
        rows = ranking.get("rows")
        groups = ranking.get("tie_groups")
        returned = ranking.get("returned_entities")
        observed_count = None
        values: List[float] = []
        ranks: List[int] = []
        if isinstance(rows, list):
            observed_count = len(rows)
            metric = ranking.get("metric")
            values = [float(row[metric]) for row in rows if isinstance(row, dict) and _is_number(row.get(metric))]
            ranks = [int(row["rank"]) for row in rows if isinstance(row, dict) and _is_number(row.get("rank"))]
        elif isinstance(groups, list):
            observed_count = sum(int(group.get("count", 0)) for group in groups if isinstance(group, dict))
            values = [float(group["value"]) for group in groups if isinstance(group, dict) and _is_number(group.get("value"))]
            ranks = [int(group["rank"]) for group in groups if isinstance(group, dict) and _is_number(group.get("rank"))]
        if observed_count is not None and _is_number(returned):
            _check(checks, "ranking_return_count", int(returned) == observed_count, "returned_entities must match emitted members", base)
        matched = ranking.get("matched_entities")
        if _is_number(matched) and _is_number(returned):
            _check(checks, "ranking_cardinality", int(matched) >= int(returned), "matched_entities must be at least returned_entities", base)
        if values and not ranking.get("partition_by"):
            direction = ranking.get("direction", "desc")
            expected = sorted(values, reverse=direction == "desc")
            _check(checks, "ranking_order", values == expected, f"Values must follow {direction} order", base)
        if ranks and not ranking.get("partition_by"):
            _check(checks, "ranking_rank_order", ranks == sorted(ranks), "Ranks must be nondecreasing", base)


def validate_tool_result(tool: str, result: Any) -> Dict[str, Any]:
    """Validate conservative mathematical invariants on a tool result."""
    checks: List[Dict[str, Any]] = []
    _walk_invariants(result, "", checks)
    if tool in {"rank_crops", "rank_parcels"} and isinstance(result, dict):
        _ranking_invariants(result, checks)
    errors = [check for check in checks if not check["passed"] and check["severity"] == "error"]
    return {
        "method": PAPER_METHODS["metamorphic_invariants"],
        "valid": not errors,
        # Keep only failures in the evidence packet.  Serializing every passed
        # recursive check would inflate the model context on large result sets.
        "checks_run": len(checks),
        "checks_failed": len(errors),
        "errors": errors,
    }


_NUMBER_RE = re.compile(
    r"(?<![\w])(?:[$€£])?-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[kKmMbB])?%?(?![\w])"
)


def numeric_surfaces(text: str) -> List[str]:
    """Extract user-visible numeric literals while ignoring digits inside IDs."""
    return [match.group(0) for match in _NUMBER_RE.finditer(text or "")]


def _surface_value(surface: str) -> float | None:
    cleaned = surface.strip().replace(",", "")
    if cleaned[:1] in "$€£":
        cleaned = cleaned[1:]
    percent = cleaned.endswith("%")
    if percent:
        cleaned = cleaned[:-1]
    multiplier = 1.0
    if cleaned[-1:].casefold() in {"k", "m", "b"}:
        multiplier = {"k": 1e3, "m": 1e6, "b": 1e9}[cleaned[-1].casefold()]
        cleaned = cleaned[:-1]
    try:
        value = float(cleaned) * multiplier
    except ValueError:
        return None
    return value / 100.0 if percent else value


def _surface_rounding_tolerance(surface: str) -> float:
    cleaned = surface.strip().lstrip("$€£").rstrip("%").replace(",", "")
    multiplier = 1.0
    if cleaned[-1:].casefold() in {"k", "m", "b"}:
        multiplier = {"k": 1e3, "m": 1e6, "b": 1e9}[cleaned[-1].casefold()]
        cleaned = cleaned[:-1]
    decimals = len(cleaned.rsplit(".", 1)[1]) if "." in cleaned else 0
    tolerance = 0.5 * (10 ** -decimals) * multiplier
    return tolerance / 100.0 if surface.strip().endswith("%") else tolerance


def _json_pointer(document: Any, pointer: str) -> tuple[bool, Any]:
    if pointer == "":
        return True, document
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        return False, None
    current = document
    for raw in pointer[1:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict) and token in current:
            current = current[token]
        elif isinstance(current, list) and token.isdigit() and int(token) < len(current):
            current = current[int(token)]
        else:
            return False, None
    return True, current


def _pointer_leaf(pointer: str) -> str | None:
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        return None
    return pointer.rsplit("/", 1)[-1].replace("~1", "/").replace("~0", "~")


_LABELED_METRIC_PATTERNS = {
    "mean_hcii": (r"\bmean hcii\b", r"\baverage hcii\b"),
    "p90_hcii": (r"\bp\s*90 hcii\b", r"\b90th[- ]percentile hcii\b"),
    "p95_hcii": (r"\bp\s*95 hcii\b", r"\b95th[- ]percentile hcii\b"),
    "max_hcii": (r"\bmax(?:imum)? hcii\b",),
    "mean_wind_idx": (r"\bmean wind(?: index)?\b", r"\baverage wind(?: index)?\b"),
    "max_wind_idx": (r"\bmax(?:imum)? wind(?: index)?\b",),
    "mean_precip_idx": (r"\bmean (?:rainfall|precipitation)(?: index)?\b", r"\baverage (?:rainfall|precipitation)(?: index)?\b"),
    "max_precip_idx": (r"\bmax(?:imum)? (?:rainfall|precipitation)(?: index)?\b",),
    "mean_flood_idx": (r"\bmean flood(?: index)?\b", r"\baverage flood(?: index)?\b"),
    "max_flood_idx": (r"\bmax(?:imum)? flood(?: index)?\b",),
}


def _labeled_metrics_near_surface(reply: str, surface: str) -> set[str]:
    position = reply.find(surface)
    if position < 0:
        return set()
    left = max(reply.rfind(".", 0, position), reply.rfind("\n", 0, position), reply.rfind(";", 0, position))
    right_candidates = [
        index for index in (
            reply.find(".", position), reply.find("\n", position), reply.find(";", position)
        ) if index >= 0
    ]
    right = min(right_candidates) if right_candidates else len(reply)
    context = reply[left + 1:right].casefold()
    return {
        metric for metric, patterns in _LABELED_METRIC_PATTERNS.items()
        if any(re.search(pattern, context) for pattern in patterns)
    }


def _all_text_numeric_surfaces(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for child in value.values():
            yield from _all_text_numeric_surfaces(child)
    elif isinstance(value, list):
        for child in value:
            yield from _all_text_numeric_surfaces(child)
    elif isinstance(value, str):
        yield from numeric_surfaces(value)


def validate_numeric_claims(
    packet: Mapping[str, Any], ledger: Sequence[Mapping[str, Any]], *, user_text: str = "",
) -> Dict[str, Any]:
    """Verify every answer number against an exact evidence value and path.

    Four-digit years may be grounded in textual evidence (for example an
    observation-window label).  All other new numbers require a structured claim.
    """
    reply = str(packet.get("reply_markdown") or "")
    claims = list(packet.get("numeric_claims") or [])
    evidence_by_id = {item.get("id"): item for item in ledger}
    # Date text is bound to exact spans, never turned into a bag of reusable numbers.
    temporal_text = []
    def collect_dates(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"event_date", "observation_window", "target_date", "date"} and isinstance(child, str):
                    temporal_text.append(child)
                else:
                    collect_dates(child)
        elif isinstance(value, list):
            for child in value: collect_dates(child)
    for item in ledger:
        if not item.get("error") and item.get("invariant_validation", {}).get("valid", True):
            collect_dates(item.get("result"))
    temporal_spans = [m.span() for text in temporal_text if len(text) >= 8
                      for m in re.finditer(re.escape(text), reply)]
    errors: List[str] = []
    from collections import Counter
    supported_surfaces = Counter()
    supported_claims = 0

    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            errors.append(f"numeric_claim_not_object:{index}")
            continue
        surface = str(claim.get("surface") or "")
        evidence_ref = claim.get("evidence_ref")
        evidence = evidence_by_id.get(evidence_ref)
        if not surface or surface not in reply:
            errors.append(f"numeric_claim_surface_missing:{index}")
        if evidence is None or evidence.get("error") or not evidence.get("invariant_validation", {}).get("valid", True):
            errors.append(f"numeric_claim_bad_evidence_ref:{index}")
            continue
        found, evidence_value = _json_pointer(evidence.get("result"), claim.get("value_path"))
        claim_value = claim.get("value")
        metric = str(claim.get("metric") or "")
        if not metric or metric != _pointer_leaf(claim.get("value_path")):
            errors.append(f"numeric_claim_metric_path_mismatch:{index}")
            continue
        labeled_metrics = _labeled_metrics_near_surface(reply, surface)
        if labeled_metrics and metric not in labeled_metrics:
            errors.append(f"numeric_claim_text_metric_mismatch:{index}")
            continue
        if not found or not _is_number(evidence_value):
            errors.append(f"numeric_claim_bad_value_path:{index}")
            continue
        if not _is_number(claim_value) or not math.isclose(float(claim_value), float(evidence_value), rel_tol=1e-9, abs_tol=1e-9):
            errors.append(f"numeric_claim_value_mismatch:{index}")
            continue
        rendered_value = _surface_value(surface)
        if rendered_value is None:
            errors.append(f"numeric_claim_surface_not_numeric:{index}")
            continue
        candidates = [float(claim_value)]
        unit = str(claim.get("unit") or "").casefold()
        if surface.endswith("%"):
            if unit in {"fraction", "ratio"}:
                candidates = [float(claim_value)]
            elif unit in {"%", "percent", "percentage", "percentage points"}:
                candidates = [float(claim_value) / 100.0]
            else:
                errors.append(f"numeric_claim_unit_mismatch:{index}")
                continue
        rounding_tolerance = _surface_rounding_tolerance(surface)
        if not any(
            math.isclose(
                rendered_value, value, rel_tol=1e-9,
                abs_tol=max(rounding_tolerance + 1e-12, abs(value) * 1e-9),
            )
            for value in candidates
        ):
            errors.append(f"numeric_claim_surface_value_mismatch:{index}")
            continue
        supported_surfaces[surface] += 1
        supported_claims += 1

    unsupported = []
    for occurrence in _NUMBER_RE.finditer(reply):
        surface = occurrence.group(0)
        if any(start <= occurrence.start() and occurrence.end() <= end for start,end in temporal_spans):
            continue
        if supported_surfaces[surface] > 0:
            supported_surfaces[surface] -= 1
            continue
        plain = surface.lstrip("$€£").rstrip("%").replace(",", "")
        try:
            numeric = float(plain.rstrip("kKmMbB"))
        except ValueError:
            numeric = -1
        unsupported.append(surface)
    for surface in sorted(set(unsupported)):
        errors.append(f"unsupported_numeric_surface:{surface}")
    return {
        "method": PAPER_METHODS["atomic_claim_lineage"],
        "valid": not errors,
        "claims_total": len(claims),
        "claims_supported": supported_claims,
        "unsupported_surfaces": unsupported,
        "errors": errors,
    }


def trustsql_reliability_score(records: Sequence[Mapping[str, Any]], penalty: float = 10.0) -> Dict[str, Any]:
    """Compute TrustSQL's RS(c) utility from answerability/answer outcomes."""
    if penalty < 0:
        raise ValueError("penalty must be nonnegative")
    outcomes = Counter()
    scores: List[float] = []
    for record in records:
        answerable = bool(record.get("answerable"))
        answered = bool(record.get("answered"))
        correct = bool(record.get("correct")) if answered else False
        if answered and answerable and correct:
            outcome, score = "correct_answer", 1.0
        elif not answered and not answerable:
            outcome, score = "correct_abstention", 1.0
        elif not answered and answerable:
            outcome, score = "unnecessary_abstention", 0.0
        else:
            outcome, score = "risky_wrong_answer", -float(penalty)
        outcomes[outcome] += 1
        scores.append(score)
    return {
        "method": PAPER_METHODS["risk_score"],
        "penalty": float(penalty),
        "n": len(scores),
        "score": sum(scores) / len(scores) if scores else None,
        "outcomes": dict(outcomes),
    }


def map_reliability_metrics(records: Sequence[Mapping[str, Any]], penalty: float = 10.0) -> Dict[str, Any]:
    """Report RS(c) plus diagnostics that identify map-answer failure modes.

    Each evaluation record accepts ``answerable``, ``answered``, ``correct``,
    ``numeric_claims_total``, ``numeric_claims_supported``, ``wrong_grain``,
    ``provenance_present``, ``paraphrase_consistent``, and
    ``invariants_passed``.  The last two may be omitted when not evaluated.
    """
    def rate(numerator: float, denominator: float) -> float | None:
        return numerator / denominator if denominator else None

    n = len(records)
    answered = sum(bool(row.get("answered")) for row in records)
    answerable = sum(bool(row.get("answerable")) for row in records)
    answered_answerable = sum(
        bool(row.get("answered")) and bool(row.get("answerable")) for row in records
    )
    correct_answered = sum(
        bool(row.get("answered")) and bool(row.get("answerable")) and bool(row.get("correct"))
        for row in records
    )
    numeric_total = sum(int(row.get("numeric_claims_total", 0) or 0) for row in records)
    numeric_supported = sum(int(row.get("numeric_claims_supported", 0) or 0) for row in records)
    wrong_grain = sum(bool(row.get("wrong_grain")) for row in records if row.get("answered"))
    provenance = sum(bool(row.get("provenance_present")) for row in records if row.get("answered"))
    paraphrases = [row for row in records if row.get("paraphrase_consistent") is not None]
    invariants = [row for row in records if row.get("invariants_passed") is not None]
    return {
        **trustsql_reliability_score(records, penalty=penalty),
        "answer_coverage": rate(answered, n),
        "answerable_coverage": rate(answered_answerable, answerable),
        "selective_error_rate": rate(answered - correct_answered, answered),
        "unsupported_numeric_claim_rate": rate(numeric_total - numeric_supported, numeric_total),
        "wrong_grain_substitution_rate": rate(wrong_grain, answered),
        "provenance_coverage": rate(provenance, answered),
        "paraphrase_consistency": rate(sum(bool(row.get("paraphrase_consistent")) for row in paraphrases), len(paraphrases)),
        "invariant_pass_rate": rate(sum(bool(row.get("invariants_passed")) for row in invariants), len(invariants)),
    }


def ranking_signature(result: Mapping[str, Any]) -> List[tuple[Any, ...]]:
    """Canonical ranking signature for permutation-invariance regression tests."""
    signature: List[tuple[Any, ...]] = []
    for ranking in result.get("rankings", []):
        metric = ranking.get("metric")
        if isinstance(ranking.get("rows"), list):
            for row in ranking["rows"]:
                entity = next((row.get(key) for key in ("county", "crop", "ALG_ID", "commodity_group") if key in row), None)
                signature.append((ranking.get("id"), row.get("rank"), entity, row.get(metric)))
        else:
            for group in ranking.get("tie_groups", []):
                members = group.get("entities") or group.get("counties") or []
                signature.append((ranking.get("id"), group.get("rank"), tuple(members), group.get("value")))
    return signature


def check_ranking_permutation_invariance(first: Mapping[str, Any], second: Mapping[str, Any]) -> bool:
    return ranking_signature(first) == ranking_signature(second)


def check_top_k_prefix(longer: Mapping[str, Any], shorter: Mapping[str, Any]) -> bool:
    long_signature = ranking_signature(longer)
    short_signature = ranking_signature(shorter)
    return long_signature[:len(short_signature)] == short_signature
