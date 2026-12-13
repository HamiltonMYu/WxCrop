"""Bounded, source-anchored checks independent of the LLM's task inventory.

This recognizes explicit imperative map operations, not arbitrary natural language.
It neither infers a location from the data query nor claims full semantic coverage.
"""
from __future__ import annotations

import copy
import datetime
import re


def explicit_actions(messages, counties):
    text = next((m.get("content", "") for m in reversed(messages)
                 if m.get("role") == "user" and isinstance(m.get("content"), str)), "")
    # Quoted examples and conditional/negative clauses are not executable commands.
    masked = re.sub(r'```[\s\S]*?```|`[^`]*`|"[^"\n]*"|“[^”]*”', lambda m: " " * len(m[0]), text)
    names = "|".join(re.escape(str(c)) for c in sorted(counties, key=lambda c: -len(str(c))))
    patterns = [
        ("set_date", re.compile(r"\b(?:set|change|move|queue|switch)\s+(?:(?:the|a)\s+)?(?:map\s+)?date\s*(?:to|=|:)\s*(\d{4}-\d{2}-\d{2})\b", re.I)),
        ("set_date", re.compile(r"(?:设置|设定|切换|调整)(?:地图)?日期(?:为|到|至|：|:)\s*(\d{4}-\d{2}-\d{2})")),
    ]
    if names:
        patterns += [
            ("zoom_to_county", re.compile(r"\b(?:zoom|pan|center|centre)\s+(?:the\s+map\s+)?(?:to|on|into)\s+(" + names + r")\b(?:\s+County\b|(?=\s*(?:[.,;!?]|$|\band\b)))", re.I)),
            ("zoom_to_county", re.compile(r"(?:缩放|平移|定位)(?:地图)?(?:到|至)\s*(" + names + r")(?:县)?", re.I)),
        ]
    found, rejected = [], []
    for tool, pattern in patterns:
        for match in pattern.finditer(masked):
            start = max(masked.rfind(c, 0, match.start()) for c in ".;!?。；！？\n") + 1
            prefix = masked[start:match.start()]
            if re.search(r"\b(?:not|never|don't|do not|if|unless|whether|example|suppose|might|would)\b|不要|别|如果|假如|例如|是否", prefix, re.I):
                continue
            value = match[1]
            if tool == "set_date":
                try:
                    datetime.date.fromisoformat(value)
                except ValueError:
                    rejected.append({"reason": "invalid_explicit_date", "span": list(match.span()), "text": text[match.start():match.end()]})
                    continue
                args = {"date": value}
            else:
                args = {"county": next(c for c in counties if str(c).casefold() == value.casefold())}
            action = {"tool": tool, "arguments": args}
            if not any(f["action"] == action for f in found):
                found.append({"action": action, "span": list(match.span()), "text": text[match.start():match.end()]})
    return {"version": "explicit-map-coverage/v1", "scope": "recognized imperatives in latest user turn only",
            "complete_nl_verification": False, "anchors": sorted(found, key=lambda a: a["span"]), "rejected": rejected}


def reconcile(spec, messages, counties, normalize):
    result = copy.deepcopy(spec)
    coverage = explicit_actions(messages, counties)
    outputs = result.setdefault("requested_outputs", [])
    errors = result.setdefault("query_contract_errors", [])
    for failure in coverage["rejected"]:
        if failure["reason"] not in errors:
            errors.append(failure["reason"])
    added = []
    for anchor in coverage["anchors"]:
        action = normalize(anchor["action"])
        same_tool = [o for o in outputs if (o.get("action") or {}).get("tool") == action["tool"]]
        if any(all(o["action"]["arguments"].get(k) == v for k, v in action["arguments"].items()) for o in same_tool):
            continue
        # An explicitly different planned destination/date requires clarification;
        # never execute both conflicting actions or silently choose an interpretation.
        anchored_args = [a["action"]["arguments"] for a in coverage["anchors"] if a["action"]["tool"] == action["tool"]]
        if any(not any(all(o["action"]["arguments"].get(k) == v for k, v in args.items()) for args in anchored_args) for o in same_tool):
            errors.append("explicit_action_conflict:" + action["tool"])
            continue
        ident = "request_action_" + str(len(outputs) + 1)
        while any(o["id"] == ident for o in outputs):
            ident += "_"
        outputs.append({"id": ident, "kind": "action", "action": action, "description": anchor["text"],
                        "operation": "action", "field": None, "required_fields": [], "entity_ref": None,
                        "group_by": [], "limit": 1, "preferred_tool": action["tool"], "requires_evidence": True,
                        "expression": None, "expression_scope": "inherited", "presentation_constraints": []})
        added.append(ident)
    coverage["added_output_ids"] = added
    result["request_coverage"] = coverage
    result["required_tools"] = sorted(set(result.get("required_tools", [])) | {o["preferred_tool"] for o in outputs if o.get("action")})
    result["enforce"] = any(o.get("requires_evidence") for o in outputs)
    return result
