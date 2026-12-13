"""Shared, lossless Crop answer protocol for API and CLI transports."""
from copy import deepcopy
from jsonschema import Draft202012Validator

ANSWER_PACKET_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "crop_answer_packet",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "reply_markdown": {"type": "string"},
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "request_id": {"type": "string"},
                            "status": {
                                "type": "string",
                                "enum": ["answered", "unavailable", "needs_clarification"],
                            },
                            "fields_used": {"type": "array", "items": {"type": "string"}},
                            "evidence_refs": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["request_id", "status", "fields_used", "evidence_refs"],
                        "additionalProperties": False,
                    },
                },
                "numeric_claims": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "claim_id": {"type": "string"},
                            "request_id": {"type": "string"},
                            "surface": {"type": "string"},
                            "value": {"type": "number"},
                            "unit": {"type": "string"},
                            "metric": {"type": "string"},
                            "evidence_ref": {"type": "string"},
                            "value_path": {"type": "string"},
                        },
                        "required": [
                            "claim_id", "request_id", "surface", "value", "unit", "metric",
                            "evidence_ref", "value_path",
                        ],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["reply_markdown", "items", "numeric_claims"],
            "additionalProperties": False,
        },
    },
}


def validate_answer_packet_protocol(packet):
    errors = sorted(Draft202012Validator(ANSWER_PACKET_RESPONSE_FORMAT["json_schema"]["schema"]).iter_errors(packet), key=lambda e: str(e.path))
    if errors:
        raise ValueError("invalid_answer_packet: " + "; ".join(e.message for e in errors))
    return deepcopy(packet)
