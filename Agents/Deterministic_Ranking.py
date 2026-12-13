"""Shared deterministic ranking engine for typed local domain adapters.

The engine knows nothing about counties, crops, parcels, or loss models. Domain
adapters supply already validated rows, comparable metrics, and field metadata.
This keeps arithmetic and tie handling out of the language model without
creating one unrestricted cross-domain tool.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping


SCHEMA_VERSION = "deterministic-ranking/v1"
_OPERATORS = frozenset({"eq", "ne", "gt", "ge", "lt", "le", "in", "not_in"})


def _normalized(value: Any) -> Any:
    return value.strip().casefold() if isinstance(value, str) else value


def _matches(
    row: Mapping[str, Any], condition: Mapping[str, Any], *,
    filter_fields: frozenset[str], numeric_fields: frozenset[str],
) -> bool:
    field = str(condition.get("field") or "")
    operator = str(condition.get("op") or "eq")
    if field not in filter_fields:
        raise ValueError(
            f"unsupported ranking filter field {field!r}; valid fields: {sorted(filter_fields)}"
        )
    if operator not in _OPERATORS:
        raise ValueError(f"unsupported ranking filter operator {operator!r}")
    actual = row.get(field)
    expected = condition.get("value")
    if operator in {"in", "not_in"}:
        options = expected if isinstance(expected, list) else [expected]
        matched = _normalized(actual) in [_normalized(value) for value in options]
        return matched if operator == "in" else not matched
    if operator == "eq":
        return _normalized(actual) == _normalized(expected)
    if operator == "ne":
        return _normalized(actual) != _normalized(expected)
    if actual is None or expected is None:
        return False
    if field in numeric_fields:
        try:
            actual, expected = float(actual), float(expected)
        except (TypeError, ValueError) as error:
            raise ValueError(f"filter value for numeric field {field!r} must be numeric") from error
    if operator == "gt":
        return actual > expected
    if operator == "ge":
        return actual >= expected
    if operator == "lt":
        return actual < expected
    return actual <= expected


def allowed_output_fields(entity_field, metric_metadata, filter_fields=()):
    """Public schema and runtime validation use the same field vocabulary."""
    return frozenset(metric_metadata) | frozenset(filter_fields) | {entity_field}


def rank_records(
    rows: Iterable[Mapping[str, Any]],
    rankings: List[Dict[str, Any]] | None,
    *,
    entity_field: str,
    metric_metadata: Mapping[str, Mapping[str, Any]],
    filter_fields: Iterable[str] = (),
    default_metric: str,
    max_n: int,
    max_rankings: int = 12,
) -> List[Dict[str, Any]]:
    """Execute validated ranking specifications over comparable domain rows."""
    numeric_fields = frozenset(metric_metadata)
    allowed_fields = allowed_output_fields(entity_field, metric_metadata, filter_fields)
    if default_metric not in numeric_fields:
        raise ValueError(f"default metric {default_metric!r} is not registered")
    prepared = [dict(row) for row in rows]
    requests = list(rankings or [{
        "id": f"top_{default_metric}", "metric": default_metric, "n": min(10, max_n),
    }])
    if not requests or len(requests) > max_rankings:
        raise ValueError(f"rankings must contain between 1 and {max_rankings} specifications")

    results = []
    for index, request in enumerate(requests, 1):
        if not isinstance(request, dict):
            raise ValueError("each ranking specification must be an object")
        metric = str(request.get("metric") or default_metric)
        if metric not in numeric_fields:
            raise ValueError(f"unsupported ranking metric {metric!r}; valid metrics: {sorted(numeric_fields)}")
        direction = str(request.get("direction") or "desc").lower()
        if direction not in {"asc", "desc"}:
            raise ValueError("ranking direction must be 'asc' or 'desc'")
        try:
            limit = int(request.get("n", 10))
        except (TypeError, ValueError) as error:
            raise ValueError(f"ranking n must be an integer from 1 through {max_n}") from error
        if not 1 <= limit <= max_n:
            raise ValueError(f"ranking n must be an integer from 1 through {max_n}")
        filters = list(request.get("filters") or [])
        if len(filters) > 12:
            raise ValueError("each ranking supports at most 12 filters")
        matched = [
            row for row in prepared
            if all(_matches(
                row, condition, filter_fields=allowed_fields, numeric_fields=numeric_fields,
            ) for condition in filters)
            and row.get(metric) is not None
        ]
        matched.sort(key=lambda row: (
            -float(row[metric]) if direction == "desc" else float(row[metric]),
            str(row.get(entity_field) or ""),
        ))

        partition_by = request.get("partition_by")
        if partition_by is not None and partition_by not in allowed_fields:
            raise ValueError(f"unsupported ranking partition field {partition_by!r}")
        include_ties = bool(request.get("include_ties", False))
        partitions: Dict[Any, List[Dict[str, Any]]] = {}
        for row in matched:
            key = row.get(partition_by) if partition_by else None
            partitions.setdefault(key, []).append(row)
        selected_with_rank = []
        for partition_value in sorted(partitions, key=lambda value: str(value)):
            candidates = partitions[partition_value]
            selected = candidates[:limit]
            if include_ties and selected and len(candidates) > limit:
                cutoff = selected[-1][metric]
                selected.extend(row for row in candidates[limit:] if row[metric] == cutoff)
            prior_value = object()
            rank = 0
            for position, row in enumerate(selected, 1):
                if row[metric] != prior_value:
                    rank = position
                    prior_value = row[metric]
                selected_with_rank.append((row, rank))

        requested_fields = list(request.get("select") or [])
        if len(requested_fields) > 12:
            raise ValueError("each ranking may select at most 12 extra fields")
        invalid_select = [field for field in requested_fields if field not in allowed_fields]
        if invalid_select:
            raise ValueError(f"unsupported ranking select fields: {invalid_select}; allowed fields: {sorted(allowed_fields)}")
        fields = []
        for field in [entity_field, metric, partition_by, *requested_fields]:
            if field is not None and field not in fields:
                fields.append(field)
        rows_output = [
            {"rank": rank, **{field: row.get(field) for field in fields}}
            for row, rank in selected_with_rank
        ]

        output_format = str(request.get("output_format") or "auto")
        if output_format not in {"auto", "rows", "tie_groups"}:
            raise ValueError("ranking output_format must be 'auto', 'rows', or 'tie_groups'")
        extra_fields = [
            field for field in requested_fields
            if field not in {entity_field, metric, partition_by}
        ]
        grouped: Dict[Any, Dict[str, Any]] = {}
        for row in rows_output:
            key = (row.get(partition_by) if partition_by else None, row["rank"], row[metric])
            group = grouped.setdefault(key, {
                "rank": row["rank"], "value": row[metric], "count": 0,
            })
            if partition_by:
                group["partition_value"] = row.get(partition_by)
            group["count"] += 1
            if extra_fields:
                group.setdefault("members", []).append({
                    entity_field: row.get(entity_field),
                    **{field: row.get(field) for field in extra_fields},
                })
            else:
                group.setdefault("entities", []).append(row.get(entity_field))
        use_groups = output_format == "tie_groups" or (
            output_format == "auto" and any(group["count"] > 1 for group in grouped.values())
        )
        result = {
            "id": str(request.get("id") or f"ranking_{index}"),
            "metric": metric,
            "metric_definition": dict(metric_metadata[metric]),
            "direction": direction,
            "filters": filters,
            "requested_n": limit,
            "include_ties": include_ties,
            "partition_by": partition_by,
            "matched_entities": len(matched),
            "returned_entities": len(selected_with_rank),
            "output_format": "tie_groups" if use_groups else "rows",
        }
        result["tie_groups" if use_groups else "rows"] = (
            list(grouped.values()) if use_groups else rows_output
        )
        results.append(result)
    return results
