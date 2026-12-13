"""Host-owned, append-only observations; no model-supplied completeness flags."""
from __future__ import annotations

import contextvars
import copy
import hashlib
import json
import time
import uuid
from pathlib import Path

ACTIVE = contextvars.ContextVar("crop_trace", default=None)


def jsonable(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [jsonable(v) for v in value]
    if hasattr(value, "__dict__"):
        return jsonable(vars(value))
    return value


class TraceRecorder:
    def __init__(self, directory=None, source=None, max_calls=8):
        self.trace_id = uuid.uuid4().hex
        self.events = []
        self.source = copy.deepcopy(source)
        self.max_calls = max_calls
        self.attempts = 0
        self.started = time.monotonic()
        self.path = Path(directory) / (self.trace_id + ".jsonl") if directory else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, kind, **payload):
        record = {"event_id": f"{self.trace_id}:{len(self.events)}", "trace_id": self.trace_id,
                  "kind": kind, "observed_at": time.time(), "elapsed_s": time.monotonic() - self.started,
                  "source": self.source, **jsonable(payload)}
        record = json.loads(json.dumps(record, default=str, allow_nan=False))
        record["previous_hash"] = self.events[-1]["record_hash"] if self.events else None
        record["record_hash"] = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        self.events.append(record)
        if self.path:
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record["event_id"]


def record_event(kind, **payload):
    recorder = ACTIVE.get()
    return recorder.append(kind, **payload) if recorder else None


def _finite(value):
    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        return None
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_finite(v) for v in value]
    return value


def finite_result(result):
    """Tool results are JSON text; Python's json writes NaN/Infinity for non-finite floats, which strict JSON (traces, receipts, HTTP) rejects.
    Replace them with null at the tool boundary so one missing value cannot abort a whole answer."""
    if not isinstance(result, str) or not any(token in result for token in ("NaN", "Infinity")):
        return result
    try:
        return json.dumps(_finite(json.loads(result)), separators=(",", ":"), ensure_ascii=False)
    except ValueError:
        return result


def result_error(result):
    try:
        payload = json.loads(result) if isinstance(result, str) else result
        return payload.get("error") if isinstance(payload, dict) else None
    except (TypeError, ValueError):
        return "invalid_result_json"


def dispatch_recorded(dispatch, name, args, actions, map_state=None):
    recorder = ACTIVE.get()
    if not recorder:
        return finite_result(dispatch(name, args, actions, map_state))
    recorder.attempts += 1
    call = recorder.append("call", tool=name, requested_args=args, context=map_state, status="requested")
    if recorder.attempts > recorder.max_calls:
        result = json.dumps({"error": "tool_call_circuit_breaker", "reason": "all-phase call budget exhausted"})
        recorder.append("observation", tool=name, read_from=[call], result=result, status="blocked")
        return result
    effective = copy.deepcopy(args)
    before = len(actions)
    start = time.process_time()
    result = finite_result(dispatch(name, args, actions, map_state))
    recorder.append("observation", tool=name, effective_args=effective, read_from=[call], result=result,
                    effects=actions[before:], status="failed" if result_error(result) else "succeeded",
                    cost={"cpu_s": time.process_time()-start, "result_bytes": len(result.encode()), "model_tokens": None})
    return result
