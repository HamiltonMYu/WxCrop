"""Public tool argument contracts and host-issued, queued-only action receipts.

Receipts attest to local queue insertion, never to application by the browser.
Their digest detects mutation; trust comes from the host execution boundary.
"""
from copy import deepcopy
import hashlib
import json

from jsonschema import Draft202012Validator, FormatChecker


ACTION_EFFECTS = {"zoom_to_county": "zoom", "set_date": "set_date"}


def close_schema(schema):
    schema = deepcopy(schema)
    if isinstance(schema, dict):
        if schema.get("type") == "object" and "properties" in schema:
            schema.setdefault("additionalProperties", False)
        return {k: close_schema(v) for k, v in schema.items()}
    if isinstance(schema, list):
        return [close_schema(v) for v in schema]
    return schema


def argument_errors(name, args, definitions):
    if name not in definitions:
        return [{"path": "/", "message": "unknown_tool"}]
    validator = Draft202012Validator(definitions[name]["parameters"], format_checker=FormatChecker())
    return [{"path": "/" + "/".join(map(str, e.absolute_path)), "message": e.message}
            for e in validator.iter_errors(args)]


def strict_parameters(parameters):
    """Structured-output plans spell optional public arguments as nullable fields."""
    result = deepcopy(parameters)
    required = set(result.get("required", []))
    for key, prop in result["properties"].items():
        if key not in required:
            result["properties"][key] = {"anyOf": [prop, {"type": "null"}]}
    result["required"] = list(result["properties"])
    return result


def bind_planner(response_format, definitions):
    result = deepcopy(response_format)
    result["json_schema"]["name"] = "crop_question_spec_v5"
    schema = result["json_schema"]["schema"]
    branches = schema["properties"]["requested_outputs"]["items"]["anyOf"]
    other = next(b for b in branches if b["properties"]["kind"]["enum"] == ["other"])
    other["properties"]["operation"]["enum"].remove("action")
    other["description"] = "Independent row lookup or interpretation outside the expression language. Actions use kind=action."
    other["properties"]["preferred_tool"]["enum"] = sorted(set(definitions) | {"none"})
    schema["properties"]["context_tools"]["items"]["enum"] = sorted(definitions)
    choices = []
    for name in ACTION_EFFECTS:
        if name not in definitions:
            continue
        choices.append({"type": "object", "properties": {
            "tool": {"type": "string", "enum": [name]},
            "arguments": strict_parameters(definitions[name]["parameters"])},
            "required": ["tool", "arguments"], "additionalProperties": False})
    props = {"kind": {"type": "string", "enum": ["action"]}, "id": {"type": "string"},
             "description": {"type": "string"}, "action": {"anyOf": choices}}
    branches.append({"type": "object", "properties": props, "required": list(props),
                     "additionalProperties": False,
                     "description": "One requested UI effect, with executable public tool arguments. Not a statistic."})
    return result


def normalize_action(action, definitions, resolve_county):
    if not isinstance(action, dict) or set(action) != {"tool", "arguments"}:
        raise ValueError("invalid_action_shape")
    name, args = action["tool"], deepcopy(action["arguments"])
    if name not in ACTION_EFFECTS or name not in definitions or not isinstance(args, dict):
        raise ValueError("invalid_action_tool_or_arguments")
    required = definitions[name]["parameters"].get("required", [])
    optional = set(definitions[name]["parameters"]["properties"]) - set(required)
    args = {k: v for k, v in args.items() if v is not None or k not in optional}
    if argument_errors(name, args, definitions):
        raise ValueError("invalid_action_arguments")
    if name == "zoom_to_county":
        county = resolve_county(args["county"])
        if not county:
            raise ValueError("unresolved_action_county")
        args["county"] = county
    return {"tool": name, "arguments": args}


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def issue_receipt(action, queued_effect):
    receipt = {"schema_version": "crop-queued-action/v1", "action": deepcopy(action),
               "queued_effect": deepcopy(queued_effect), "status": "queued"}
    return {**receipt, "receipt_id": _digest(receipt)}


def matches(action, packet, definitions, resolve_county):
    try:
        result = packet["result"]
        receipt = result["action_receipt"]
        body = {k: v for k, v in receipt.items() if k != "receipt_id"}
        if (packet.get("error") or not packet.get("invariant_validation", {}).get("valid", True)
                or result.get("status") != "queued" or receipt["status"] != "queued"
                or receipt["schema_version"] != "crop-queued-action/v1"
                or receipt["receipt_id"] != _digest(body) or receipt["action"] != action
                or normalize_action({"tool": packet["tool"], "arguments": packet["args"]}, definitions, resolve_county) != action
                or receipt["queued_effect"]["type"] != ACTION_EFFECTS[action["tool"]]):
            return False
        effect, args = receipt["queued_effect"], action["arguments"]
        if action["tool"] == "set_date":
            return effect.get("date") == args["date"]
        return all(isinstance(effect.get(k), (float, int)) for k in ("lat", "lon", "zoom")) and (
            "zoom" not in args or effect["zoom"] == args["zoom"])
    except (KeyError, TypeError, ValueError):
        return False


def render(receipt, chinese=False):
    action = receipt["action"]
    args = action["arguments"]
    if action["tool"] == "zoom_to_county":
        return (f"正在将地图缩放至 {args['county']} County。" if chinese else
                f"The map is being zoomed to {args['county']} County.")
    return (f"正在将地图日期设为 {args['date']}。" if chinese else
            f"The map date is being set to {args['date']}.")
