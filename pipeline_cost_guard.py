"""Cross-process, per-query paid-API cost circuit breaker.

Every paid call reserves a conservative worst-case amount in a shared SQLite
ledger before it is sent.  The reservation is atomically replaced with the
actual API usage cost after the response arrives.  A query is stopped before a
new reservation could take its aggregate cost above the configured limit.

The ledger is deliberately file-backed: async-chat work runs in threads and the
interactive code generator uses ``multiprocessing`` with the spawn start method.
All of them must consume the same query budget.
"""

from __future__ import annotations

import contextlib
import contextvars
import datetime as _dt
import json
import os
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, Mapping, Optional


DEFAULT_QUERY_LIMIT_USD = 10.0
DEFAULT_MAX_OUTPUT_TOKENS = 4096
PRICING_VERSION = "official-openai-pricing-2026-10-04"

# USD per one million tokens. GPT-6 Sol, GPT-5.6 Sol, and GPT-5.4 values come from the
# official model pages as of PRICING_VERSION.  Unknown models deliberately use
# a much more expensive fallback so an unreviewed model change fails safely.
_MODEL_PRICING: Dict[str, Dict[str, float]] = {
    "gpt-6-sol": {"input": 2.00, "cached": 0.20, "output": 10.00,
                  "long_input": 4.00, "long_cached": 0.40, "long_output": 15.00},
    "gpt-5.6-sol": {"input": 4.00, "cached": 0.40, "output": 20.00,
                    "long_input": 8.00, "long_cached": 0.80, "long_output": 30.00},
    "gpt-5.6": {"input": 4.00, "cached": 0.40, "output": 20.00,
                "long_input": 8.00, "long_cached": 0.80, "long_output": 30.00},
    "gpt-5.6-terra": {"input": 2.00, "cached": 0.20, "output": 12.00,
                      "long_input": 4.00, "long_cached": 0.40, "long_output": 18.00},
    "gpt-5.6-luna": {"input": 0.20, "cached": 0.02, "output": 1.20,
                     "long_input": 0.40, "long_cached": 0.04, "long_output": 1.80},
    "gpt-5.4": {"input": 2.50, "cached": 0.25, "output": 15.00,
                "long_input": 5.00, "long_cached": 0.50, "long_output": 22.50},
    "gpt-5": {"input": 1.25, "cached": 0.125, "output": 10.00},
    "gpt-4o": {"input": 2.50, "cached": 1.25, "output": 10.00},
    "gpt-4o-mini": {"input": 0.15, "cached": 0.075, "output": 0.60},
}
_UNKNOWN_MODEL_PRICING = {"input": 30.00, "cached": 30.00, "output": 180.00,
                          "long_input": 60.00, "long_cached": 60.00, "long_output": 270.00}
_LONG_CONTEXT_THRESHOLD = 272_000
_WEB_SEARCH_CALL_USD = 0.01

# Search-result payload size is controlled by the provider. These context
# ceilings let preflight reserve the whole remaining window for web calls.
_MODEL_CONTEXT_TOKENS: Dict[str, int] = {
    "gpt-6-sol": 1_050_000,
    "gpt-5.6-sol": 1_050_000,
    "gpt-5.6": 1_050_000,
    "gpt-5.6-terra": 1_050_000,
    "gpt-5.6-luna": 1_050_000,
    "gpt-5.4": 1_050_000,
    "gpt-5": 400_000,
    "gpt-4o": 128_000,
    "gpt-4o-mini": 128_000,
}
_UNKNOWN_MODEL_CONTEXT_TOKENS = 128_000

_QUERY_ID: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "pipeline_cost_query_id", default=None
)
_QUERY_LABEL: contextvars.ContextVar[str] = contextvars.ContextVar(
    "pipeline_cost_query_label", default="pipeline-query"
)
_QUERY_LIMIT_OVERRIDE_USD: contextvars.ContextVar[Optional[float]] = contextvars.ContextVar(
    "pipeline_cost_query_limit_override_usd", default=None
)
_INIT_LOCK = threading.Lock()
_INITIALIZED_PATHS: set[str] = set()


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def query_limit_usd() -> float:
    try:
        value = float(os.getenv("PIPELINE_QUERY_COST_LIMIT_USD", str(DEFAULT_QUERY_LIMIT_USD)))
    except ValueError:
        value = DEFAULT_QUERY_LIMIT_USD
    return max(0.01, min(value, DEFAULT_QUERY_LIMIT_USD))


def _db_path() -> Path:
    configured = os.getenv("PIPELINE_COST_LEDGER_PATH")
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parent / "runtime" / "pipeline_cost_ledger.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30, isolation_level=None)
    try:
        path.chmod(0o600)
    except OSError:
        # Some managed/read-only deployments control permissions externally.
        # The database operation below will still surface a useful error there.
        pass
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    key = str(path)
    if key not in _INITIALIZED_PATHS:
        with _INIT_LOCK:
            if key not in _INITIALIZED_PATHS:
                conn.executescript(
                    """
                    PRAGMA journal_mode=WAL;
                    CREATE TABLE IF NOT EXISTS query_budgets (
                        query_id TEXT PRIMARY KEY,
                        label TEXT NOT NULL,
                        limit_usd REAL NOT NULL,
                        spent_usd REAL NOT NULL DEFAULT 0,
                        reserved_usd REAL NOT NULL DEFAULT 0,
                        status TEXT NOT NULL DEFAULT 'active',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS cost_reservations (
                        reservation_id TEXT PRIMARY KEY,
                        query_id TEXT NOT NULL,
                        endpoint TEXT NOT NULL,
                        model TEXT NOT NULL,
                        estimated_input_tokens INTEGER NOT NULL,
                        max_output_tokens INTEGER NOT NULL,
                        estimated_usd REAL NOT NULL,
                        actual_input_tokens INTEGER,
                        actual_cached_tokens INTEGER,
                        actual_output_tokens INTEGER,
                        actual_web_search_calls INTEGER,
                        actual_usd REAL,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        settled_at TEXT,
                        FOREIGN KEY(query_id) REFERENCES query_budgets(query_id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_cost_reservations_query
                    ON cost_reservations(query_id, created_at);
                    """
                )
                _INITIALIZED_PATHS.add(key)
    return conn


class PipelineCostLimitExceeded(RuntimeError):
    """Hard query stop handled explicitly at fallback and HTTP boundaries."""

    def __init__(
        self,
        *,
        query_id: str,
        limit_usd: float,
        spent_usd: float,
        reserved_usd: float,
        next_estimate_usd: float,
        model: str,
        endpoint: str,
    ) -> None:
        self.query_id = query_id
        self.limit_usd = float(limit_usd)
        self.spent_usd = float(spent_usd)
        self.reserved_usd = float(reserved_usd)
        self.next_estimate_usd = float(next_estimate_usd)
        self.model = str(model)
        self.endpoint = str(endpoint)
        super().__init__(self.message)

    @property
    def message(self) -> str:
        projected = self.spent_usd + self.reserved_usd + self.next_estimate_usd
        return (
            "Pipeline cost circuit breaker stopped this query before the next paid call: "
            f"spent=${self.spent_usd:.4f}, in_flight=${self.reserved_usd:.4f}, "
            f"next conservative estimate=${self.next_estimate_usd:.4f}, "
            f"projected=${projected:.4f}, limit=${self.limit_usd:.2f}."
        )

    def __str__(self) -> str:
        return self.message

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": "pipeline_cost_limit_exceeded",
            "message": self.message,
            "query_id": self.query_id,
            "limit_usd": round(self.limit_usd, 6),
            "spent_usd": round(self.spent_usd, 6),
            "reserved_usd": round(self.reserved_usd, 6),
            "next_estimate_usd": round(self.next_estimate_usd, 6),
            "model": self.model,
            "endpoint": self.endpoint,
            "pricing_version": PRICING_VERSION,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PipelineCostLimitExceeded":
        return cls(
            query_id=str(payload.get("query_id") or "unknown"),
            limit_usd=float(payload.get("limit_usd") or DEFAULT_QUERY_LIMIT_USD),
            spent_usd=float(payload.get("spent_usd") or 0),
            reserved_usd=float(payload.get("reserved_usd") or 0),
            next_estimate_usd=float(payload.get("next_estimate_usd") or 0),
            model=str(payload.get("model") or "unknown"),
            endpoint=str(payload.get("endpoint") or "unknown"),
        )


def reraise_cost_limit(exc: BaseException) -> None:
    """Prevent broad legacy fallback handlers from swallowing the circuit break."""
    if isinstance(exc, PipelineCostLimitExceeded):
        raise exc


def current_query_id() -> Optional[str]:
    return _QUERY_ID.get()


def submit_with_cost_context(executor: Any, fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> Any:
    """Submit work while preserving this query ID in a worker thread.

    ``ThreadPoolExecutor`` does not propagate ``ContextVar`` state itself. Each
    task gets its own copied context so concurrent work can safely share the
    same SQLite-backed aggregate budget.
    """
    context = contextvars.copy_context()
    return executor.submit(context.run, fn, *args, **kwargs)


@contextlib.contextmanager
def query_cost_scope(
    query_id: Optional[str] = None,
    *,
    label: str = "pipeline-query",
) -> Iterator[str]:
    """Activate one aggregate query ledger in this execution context."""
    qid = str(query_id or uuid.uuid4())
    token_id = _QUERY_ID.set(qid)
    token_label = _QUERY_LABEL.set(str(label or "pipeline-query"))
    try:
        yield qid
    finally:
        _QUERY_LABEL.reset(token_label)
        _QUERY_ID.reset(token_id)


@contextlib.contextmanager
def query_cost_limit_scope(limit_usd: float) -> Iterator[float]:
    """Temporarily lower the active query's ceiling for one agent/workflow.

    The override can never raise the process-wide ``PIPELINE_QUERY_COST_LIMIT_USD``
    ceiling. It must be installed before the first paid call creates the ledger row.
    """
    try:
        requested = float(limit_usd)
    except (TypeError, ValueError) as error:
        raise ValueError("query cost limit override must be numeric") from error
    effective = max(0.01, min(requested, query_limit_usd()))
    token = _QUERY_LIMIT_OVERRIDE_USD.set(effective)
    try:
        yield effective
    finally:
        _QUERY_LIMIT_OVERRIDE_USD.reset(token)


def _ensure_query(conn: sqlite3.Connection, query_id: str) -> sqlite3.Row:
    now = _now()
    limit = _QUERY_LIMIT_OVERRIDE_USD.get()
    if limit is None:
        limit = query_limit_usd()
    conn.execute(
        """
        INSERT INTO query_budgets
            (query_id, label, limit_usd, spent_usd, reserved_usd, status, created_at, updated_at)
        VALUES (?, ?, ?, 0, 0, 'active', ?, ?)
        ON CONFLICT(query_id) DO NOTHING
        """,
        (query_id, _QUERY_LABEL.get(), limit, now, now),
    )
    override = _QUERY_LIMIT_OVERRIDE_USD.get()
    if override is not None:
        conn.execute(
            "UPDATE query_budgets SET limit_usd=MIN(limit_usd, ?), updated_at=? WHERE query_id=?",
            (override, now, query_id),
        )
    row = conn.execute(
        "SELECT * FROM query_budgets WHERE query_id = ?", (query_id,)
    ).fetchone()
    if row is None:
        raise RuntimeError("failed to initialize pipeline cost ledger")
    return row


def budget_snapshot(query_id: Optional[str] = None) -> Dict[str, Any]:
    qid = str(query_id or current_query_id() or "")
    if not qid:
        return {
            "query_id": None,
            "limit_usd": query_limit_usd(),
            "spent_usd": 0.0,
            "reserved_usd": 0.0,
            "status": "not_started",
            "pricing_version": PRICING_VERSION,
        }
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM query_budgets WHERE query_id = ?", (qid,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return {
            "query_id": qid,
            "limit_usd": query_limit_usd(),
            "spent_usd": 0.0,
            "reserved_usd": 0.0,
            "status": "not_started",
            "pricing_version": PRICING_VERSION,
        }
    return {
        "query_id": qid,
        "label": str(row["label"]),
        "limit_usd": round(float(row["limit_usd"]), 6),
        "spent_usd": round(float(row["spent_usd"]), 6),
        "reserved_usd": round(float(row["reserved_usd"]), 6),
        "remaining_usd": round(max(0.0, float(row["limit_usd"]) - float(row["spent_usd"]) - float(row["reserved_usd"])), 6),
        "status": str(row["status"]),
        "pricing_version": PRICING_VERSION,
    }


def _stringify_payload(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))
    except Exception:
        return str(value)


def estimate_tokens(value: Any, model: str = "") -> int:
    text = _stringify_payload(value)
    if not text:
        return 0
    try:
        import tiktoken
        try:
            encoding = tiktoken.encoding_for_model(str(model or ""))
        except Exception:
            encoding = tiktoken.get_encoding("cl100k_base")
        raw = len(encoding.encode(text))
    except Exception:
        raw = max(1, (len(text) + 3) // 4)
    # Message framing, tool schemas, tokenizer drift, and serialization overhead.
    return max(1, int(raw * 1.12) + 256)


def _pricing(model: str) -> Dict[str, float]:
    name = str(model or "").strip().lower()
    if name in _MODEL_PRICING:
        return _MODEL_PRICING[name]
    # Snapshot IDs retain their base model prefix.
    for prefix in sorted(_MODEL_PRICING, key=len, reverse=True):
        if name.startswith(prefix + "-"):
            return _MODEL_PRICING[prefix]
    return _UNKNOWN_MODEL_PRICING


def _context_tokens(model: str) -> int:
    name = str(model or "").strip().lower()
    if name in _MODEL_CONTEXT_TOKENS:
        return _MODEL_CONTEXT_TOKENS[name]
    for prefix in sorted(_MODEL_CONTEXT_TOKENS, key=len, reverse=True):
        if name.startswith(prefix + "-"):
            return _MODEL_CONTEXT_TOKENS[prefix]
    return _UNKNOWN_MODEL_CONTEXT_TOKENS


def _regional_uplift() -> float:
    explicit = os.getenv("PIPELINE_COST_REGIONAL_UPLIFT")
    if explicit is not None:
        try:
            return max(1.0, float(explicit))
        except ValueError:
            return 1.10
    base_url = str(os.getenv("OPENAI_BASE_URL") or "").lower()
    return 1.10 if "us.api.openai.com" in base_url else 1.0


def calculate_cost_usd(
    *,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
    web_search_calls: int = 0,
) -> float:
    rates = _pricing(model)
    total_input = max(0, int(input_tokens))
    cached = min(total_input, max(0, int(cached_tokens)))
    uncached = total_input - cached
    is_long = total_input > _LONG_CONTEXT_THRESHOLD and "long_input" in rates
    input_rate = rates.get("long_input" if is_long else "input", rates["input"])
    cached_rate = rates.get("long_cached" if is_long else "cached", rates.get("cached", input_rate))
    output_rate = rates.get("long_output" if is_long else "output", rates["output"])
    token_cost = (
        uncached * input_rate + cached * cached_rate + max(0, int(output_tokens)) * output_rate
    ) / 1_000_000
    return (token_cost + max(0, int(web_search_calls)) * _WEB_SEARCH_CALL_USD) * _regional_uplift()


def _web_search_call_budget(kwargs: Mapping[str, Any]) -> int:
    tools = kwargs.get("tools")
    if not isinstance(tools, list):
        return 0
    has_search = any(
        isinstance(tool, Mapping)
        and str(tool.get("type") or "").lower() in {"web_search", "web_search_preview"}
        for tool in tools
    )
    if not has_search:
        return 0
    try:
        max_calls = max(1, int(kwargs.get("max_tool_calls") or 1))
    except (TypeError, ValueError):
        max_calls = 1
    return max_calls


def _reserve(
    *,
    endpoint: str,
    model: str,
    input_tokens: int,
    max_output_tokens: int,
    web_search_calls: int,
    web_search_content_tokens: int,
) -> tuple[str, str, float]:
    query_id = current_query_id()
    if not query_id:
        # CLI/direct-library callers still receive a guard; one implicit query is
        # created for the call when no HTTP/async lifecycle established a scope.
        query_id = "implicit-" + uuid.uuid4().hex
        _QUERY_ID.set(query_id)
        _QUERY_LABEL.set("implicit-paid-call")
    projected_input = max(0, input_tokens) + max(0, web_search_content_tokens)
    estimate = calculate_cost_usd(
        model=model,
        input_tokens=projected_input,
        output_tokens=max_output_tokens,
        web_search_calls=web_search_calls,
    )
    reservation_id = uuid.uuid4().hex
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = _ensure_query(conn, query_id)
        spent = float(row["spent_usd"])
        reserved = float(row["reserved_usd"])
        limit = float(row["limit_usd"])
        if str(row["status"]) == "tripped" or spent + reserved + estimate > limit + 1e-12:
            conn.execute(
                "UPDATE query_budgets SET status='tripped', updated_at=? WHERE query_id=?",
                (_now(), query_id),
            )
            conn.commit()
            raise PipelineCostLimitExceeded(
                query_id=query_id,
                limit_usd=limit,
                spent_usd=spent,
                reserved_usd=reserved,
                next_estimate_usd=estimate,
                model=model,
                endpoint=endpoint,
            )
        now = _now()
        conn.execute(
            """
            INSERT INTO cost_reservations
                (reservation_id, query_id, endpoint, model, estimated_input_tokens,
                 max_output_tokens, estimated_usd, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'reserved', ?)
            """,
            (reservation_id, query_id, endpoint, model, input_tokens, max_output_tokens, estimate, now),
        )
        conn.execute(
            "UPDATE query_budgets SET reserved_usd=reserved_usd+?, updated_at=? WHERE query_id=?",
            (estimate, now, query_id),
        )
        conn.commit()
        return reservation_id, query_id, estimate
    except BaseException:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def _usage_value(obj: Any, *names: str) -> int:
    for name in names:
        if isinstance(obj, Mapping) and obj.get(name) is not None:
            try:
                return int(obj.get(name) or 0)
            except (TypeError, ValueError):
                continue
        value = getattr(obj, name, None)
        if value is not None:
            try:
                return int(value or 0)
            except (TypeError, ValueError):
                continue
    return 0


def _actual_usage(response: Any, endpoint: str) -> tuple[int, int, int, int]:
    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, Mapping):
        usage = response.get("usage")
    input_tokens = _usage_value(usage, "input_tokens", "prompt_tokens")
    output_tokens = _usage_value(usage, "output_tokens", "completion_tokens")
    details = None
    if isinstance(usage, Mapping):
        details = usage.get("input_tokens_details") or usage.get("prompt_tokens_details")
    elif usage is not None:
        details = getattr(usage, "input_tokens_details", None) or getattr(usage, "prompt_tokens_details", None)
    cached_tokens = _usage_value(details, "cached_tokens")
    if endpoint == "anthropic.messages":
        cache_read = _usage_value(usage, "cache_read_input_tokens")
        cache_write = _usage_value(usage, "cache_creation_input_tokens")
        input_tokens += cache_read + cache_write
        cached_tokens += cache_read
    web_calls = 0
    output = getattr(response, "output", None)
    if output is None and isinstance(response, Mapping):
        output = response.get("output")
    for item in output or []:
        item_type = item.get("type") if isinstance(item, Mapping) else getattr(item, "type", None)
        if item_type == "web_search_call":
            web_calls += 1
    return input_tokens, cached_tokens, output_tokens, web_calls


def _settle(
    reservation_id: str,
    *,
    model: str,
    endpoint: str,
    response: Any = None,
    failed: bool = False,
) -> None:
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM cost_reservations WHERE reservation_id=?", (reservation_id,)
        ).fetchone()
        if row is None or str(row["status"]) != "reserved":
            conn.commit()
            return
        estimate = float(row["estimated_usd"])
        query_id = str(row["query_id"])
        if failed or response is None:
            # A transport failure can be ambiguous after request submission. Keep
            # the full reservation charged so retries cannot bypass the hard cap.
            actual = estimate
            input_tokens = cached_tokens = output_tokens = web_calls = None
            status = "failed_conservative"
        else:
            input_tokens, cached_tokens, output_tokens, web_calls = _actual_usage(response, endpoint)
            if input_tokens <= 0 and output_tokens <= 0:
                actual = estimate
                status = "settled_no_usage_conservative"
            else:
                actual = calculate_cost_usd(
                    model=model,
                    input_tokens=input_tokens,
                    cached_tokens=cached_tokens,
                    output_tokens=output_tokens,
                    web_search_calls=web_calls,
                )
                # Reservation should dominate. If a provider reports more usage,
                # record it honestly and trip the ledger immediately.
                status = "settled"
        now = _now()
        conn.execute(
            """
            UPDATE cost_reservations SET
                actual_input_tokens=?, actual_cached_tokens=?, actual_output_tokens=?,
                actual_web_search_calls=?, actual_usd=?, status=?, settled_at=?
            WHERE reservation_id=?
            """,
            (input_tokens, cached_tokens, output_tokens, web_calls, actual, status, now, reservation_id),
        )
        conn.execute(
            """
            UPDATE query_budgets SET
                reserved_usd=max(0, reserved_usd-?),
                spent_usd=spent_usd+?,
                status=CASE WHEN spent_usd+? > limit_usd THEN 'tripped' ELSE status END,
                updated_at=?
            WHERE query_id=?
            """,
            (estimate, actual, actual, now, query_id),
        )
        conn.commit()
    except BaseException:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def _max_output_tokens(kwargs: Mapping[str, Any]) -> int:
    for key in ("max_output_tokens", "max_completion_tokens", "max_tokens"):
        value = kwargs.get(key)
        if value is not None:
            try:
                return max(1, int(value))
            except (TypeError, ValueError):
                pass
    return max(1, int(os.getenv("PIPELINE_DEFAULT_MAX_OUTPUT_TOKENS", str(DEFAULT_MAX_OUTPUT_TOKENS))))


def guarded_openai_call(
    create_fn: Callable[..., Any],
    *,
    endpoint: str,
    **kwargs: Any,
) -> Any:
    """Reserve, execute, and settle one OpenAI Responses/Chat request."""
    # The reservation is only a hard ceiling if the request has the same output
    # cap. Add one before invoking the SDK when a legacy call site omitted it.
    if not any(
        kwargs.get(key) is not None
        for key in ("max_output_tokens", "max_completion_tokens", "max_tokens")
    ):
        default_max = max(
            1,
            int(
                os.getenv(
                    "PIPELINE_DEFAULT_MAX_OUTPUT_TOKENS",
                    str(DEFAULT_MAX_OUTPUT_TOKENS),
                )
            ),
        )
        if endpoint == "responses":
            kwargs["max_output_tokens"] = default_max
        else:
            kwargs["max_completion_tokens"] = default_max

    tools = kwargs.get("tools")
    has_web_search = isinstance(tools, list) and any(
        isinstance(tool, Mapping)
        and str(tool.get("type") or "").lower() in {"web_search", "web_search_preview"}
        for tool in tools
    )
    if has_web_search and kwargs.get("max_tool_calls") is None:
        kwargs["max_tool_calls"] = max(
            1,
            int(os.getenv("PIPELINE_DEFAULT_MAX_TOOL_CALLS", "10")),
        )

    model = str(kwargs.get("model") or "unknown")
    payload_for_count = {
        "instructions": kwargs.get("instructions"),
        "input": kwargs.get("input"),
        "messages": kwargs.get("messages"),
        "tools": kwargs.get("tools"),
        "text": kwargs.get("text"),
        "response_format": kwargs.get("response_format"),
    }
    input_tokens = estimate_tokens(payload_for_count, model)
    max_output = _max_output_tokens(kwargs)
    web_calls = _web_search_call_budget(kwargs)
    # Search result size is provider-controlled. Reserve every remaining input
    # token in the model context rather than relying on an average result size.
    search_content_tokens = (
        max(0, _context_tokens(model) - max_output - input_tokens)
        if web_calls
        else 0
    )
    reservation_id, _query_id, _estimate = _reserve(
        endpoint=endpoint,
        model=model,
        input_tokens=input_tokens,
        max_output_tokens=max_output,
        web_search_calls=web_calls,
        web_search_content_tokens=search_content_tokens,
    )
    try:
        response = create_fn(**kwargs)
    except BaseException:
        _settle(reservation_id, model=model, endpoint=endpoint, failed=True)
        raise
    _settle(reservation_id, model=model, endpoint=endpoint, response=response)
    return response


def guarded_paid_callable(
    call: Callable[[], Any],
    *,
    endpoint: str,
    model: str,
    input_payload: Any,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
) -> Any:
    """Guard a paid model SDK whose create signature is not OpenAI-compatible."""
    input_tokens = estimate_tokens(input_payload, model)
    reservation_id, _query_id, _estimate = _reserve(
        endpoint=endpoint,
        model=model,
        input_tokens=input_tokens,
        max_output_tokens=max(1, int(max_output_tokens)),
        web_search_calls=0,
        web_search_content_tokens=0,
    )
    try:
        response = call()
    except BaseException:
        _settle(reservation_id, model=model, endpoint=endpoint, failed=True)
        raise
    _settle(reservation_id, model=model, endpoint=endpoint, response=response)
    return response


def guarded_responses_create(client: Any, **kwargs: Any) -> Any:
    return guarded_openai_call(client.responses.create, endpoint="responses", **kwargs)


def guarded_chat_completions_create(client: Any, **kwargs: Any) -> Any:
    return guarded_openai_call(client.chat.completions.create, endpoint="chat.completions", **kwargs)


def reset_ledger_for_tests(path: Path) -> None:
    """Test-only helper; callers must point it at an isolated temporary path."""
    resolved = str(path.resolve())
    _INITIALIZED_PATHS.discard(resolved)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(resolved + suffix)
        if candidate.exists():
            candidate.unlink()


__all__ = [
    "DEFAULT_QUERY_LIMIT_USD",
    "PRICING_VERSION",
    "PipelineCostLimitExceeded",
    "budget_snapshot",
    "calculate_cost_usd",
    "current_query_id",
    "estimate_tokens",
    "guarded_chat_completions_create",
    "guarded_openai_call",
    "guarded_paid_callable",
    "guarded_responses_create",
    "query_cost_scope",
    "query_cost_limit_scope",
    "query_limit_usd",
    "reraise_cost_limit",
    "submit_with_cost_context",
]
