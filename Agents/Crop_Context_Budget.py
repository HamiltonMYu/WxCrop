"""Lossless references for duplicated context; full observations stay in the trace.

Never truncate user instructions, evidence values, tool-call IDs, or public schemas.
If duplication removal is insufficient, fail locally before an oversized API call.
"""
import copy
import hashlib
import json
from types import SimpleNamespace


class ContextBudgetExceeded(ValueError):
    pass


DEFAULT_REQUEST_LIMIT_BYTES = 256 * 1024
MAX_REQUEST_LIMIT_BYTES = 512 * 1024


def byte_size(value):
    return len(json.dumps(value, ensure_ascii=False, default=str).encode("utf-8"))


def compact_request(request, limit=DEFAULT_REQUEST_LIMIT_BYTES):
    result = copy.deepcopy(request)
    tools = {t["function"]["name"]: t for t in result.get("tools", [])}
    seen = {}

    def plain(value):
        if isinstance(value, SimpleNamespace):
            return {k: plain(v) for k, v in vars(value).items()}
        if isinstance(value, list):
            return [plain(v) for v in value]
        return value

    def compact(value, location):
        if not isinstance(value, dict):
            return value
        value = copy.deepcopy(value)
        definitions = value.get("tools")
        if isinstance(definitions, list) and definitions and all(
                isinstance(t, dict) and t.get("function", {}).get("name") in tools
                and t == tools[t["function"]["name"]] for t in definitions):
            value.pop("tools")
            value["tool_schema_reference"] = "Identical schemas are in this request's tools field."
            value["available_tools"] = [t["function"]["name"] for t in definitions]
        key = hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if byte_size(value) > 1000:
            if key in seen:
                return {"context_reference": seen[key], "note": "Identical full observation already shown at that reference; no new facts."}
            seen[key] = location
        return value

    for index, message in enumerate(result.get("messages", [])):
        if hasattr(message, "model_dump"):
            message = message.model_dump(exclude_none=True)
            result["messages"][index] = message
        elif isinstance(message, SimpleNamespace):
            message = plain(message)
            result["messages"][index] = message
        content = message.get("content")
        if not isinstance(content, str):
            continue
        if message.get("role") == "tool":
            try:
                message["content"] = json.dumps(compact(json.loads(content), "tool_call:" + message["tool_call_id"]), ensure_ascii=False)
            except (ValueError, TypeError):
                pass
        marker = "\nEvidence ledger:\n"
        if message.get("role") == "system" and marker in content:
            prefix, payload = content.split(marker, 1)
            ledger = json.loads(payload)
            for packet in ledger:
                if isinstance(packet.get("result"), dict):
                    packet["result"] = compact(packet["result"], "evidence:" + packet["id"] + "/result")
            message["content"] = prefix + marker + json.dumps(ledger, ensure_ascii=False)
    if byte_size(result) > limit:
        raise ContextBudgetExceeded("context_budget_exceeded_after_deduplication")
    return result
