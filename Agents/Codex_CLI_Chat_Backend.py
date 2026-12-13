"""Chat Completions compatibility layer backed by ``codex exec``.

This module lets the Crop Agent use a local Codex CLI session authenticated with
ChatGPT instead of making usage-billed OpenAI API calls. It is enabled in two
cases only: regression tests (``CROP_CHAT_TEST_MODE=1``) and a single-user local
install where the person at the keyboard owns the logged-in subscription
(``CROP_CHAT_USER_SUBSCRIPTION=1``, set by ``local_app.py``, which listens on the
loopback interface only). It must never be enabled on a server other people can
reach, because every visitor would then spend that one subscription. It
does not let Codex replace the agent: Codex emits only planner objects,
function-call requests, or answer packets; the production Crop Agent still owns
tool dispatch, evidence tracking, validation, and deterministic fallbacks.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Mapping


BACKEND_ENV = "CROP_CHAT_LLM_BACKEND"
TEST_MODE_ENV = "CROP_CHAT_TEST_MODE"
USER_SUBSCRIPTION_ENV = "CROP_CHAT_USER_SUBSCRIPTION"
CODEX_MODEL_ENV = "CROP_CHAT_CODEX_MODEL"
CODEX_REASONING_ENV = "CROP_CHAT_CODEX_REASONING_EFFORT"
CODEX_TIMEOUT_ENV = "CROP_CHAT_CODEX_TIMEOUT_SECONDS"

OPENAI_BACKEND = "openai_api"
CODEX_BACKEND = "codex_cli"

_MODEL_ALIASES = {
    "gpt-5.6-sol": "gpt-5.6-sol",
    "5.6-sol": "gpt-5.6-sol",
    "sol": "gpt-5.6-sol",
    "gpt-5.3-codex-spark": "gpt-5.3-codex-spark",
    "5.3-codex-spark": "gpt-5.3-codex-spark",
    "codex-5.3": "gpt-5.3-codex-spark",
    "5.3": "gpt-5.3-codex-spark",
}
_REASONING_LEVELS = frozenset({"low", "medium", "high", "xhigh"})
_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_AUTH_LOCK = threading.Lock()
_AUTH_BINARY: str | None = None


class CodexCLIBackendError(RuntimeError):
    """Raised when the guarded test-only Codex backend cannot run safely."""


def backend_name() -> str:
    value = str(os.getenv(BACKEND_ENV, OPENAI_BACKEND)).strip().casefold()
    aliases = {
        "openai": OPENAI_BACKEND,
        "api": OPENAI_BACKEND,
        OPENAI_BACKEND: OPENAI_BACKEND,
        "codex": CODEX_BACKEND,
        CODEX_BACKEND: CODEX_BACKEND,
    }
    if value not in aliases:
        raise CodexCLIBackendError(
            f"Unsupported {BACKEND_ENV}={value!r}; use {OPENAI_BACKEND!r} or {CODEX_BACKEND!r}."
        )
    selected = aliases[value]
    if selected == CODEX_BACKEND and not any(
        str(os.getenv(name, "")).strip().casefold() in _TRUE_VALUES for name in (TEST_MODE_ENV, USER_SUBSCRIPTION_ENV)
    ):
        raise CodexCLIBackendError(
            f"{CODEX_BACKEND} is test-only; set {TEST_MODE_ENV}=1 in the isolated test process, "
            f"or start the single-user local app (local_app.py), which sets {USER_SUBSCRIPTION_ENV}=1."
        )
    return selected


def codex_model_name() -> str:
    requested = str(os.getenv(CODEX_MODEL_ENV, "gpt-5.6-sol")).strip().casefold()
    model = _MODEL_ALIASES.get(requested)
    if not model:
        raise CodexCLIBackendError(
            f"Unsupported {CODEX_MODEL_ENV}={requested!r}; supported models are "
            "gpt-5.6-sol and gpt-5.3-codex-spark."
        )
    return model


def _reasoning_effort() -> str:
    value = str(os.getenv(CODEX_REASONING_ENV, "medium")).strip().casefold()
    if value not in _REASONING_LEVELS:
        raise CodexCLIBackendError(
            f"Unsupported {CODEX_REASONING_ENV}={value!r}; choose one of {sorted(_REASONING_LEVELS)}."
        )
    return value


def _timeout_seconds() -> int:
    try:
        value = int(os.getenv(CODEX_TIMEOUT_ENV, "300"))
    except ValueError:
        value = 300
    return max(30, min(value, 900))


def _codex_binary() -> str:
    binary = shutil.which("codex")
    if not binary:
        raise CodexCLIBackendError("The codex CLI is not installed or is not on PATH.")
    return binary


def _subprocess_env() -> Dict[str, str]:
    env = dict(os.environ)
    # A test explicitly requesting subscription-backed execution must never be
    # silently converted into usage-billed API-key execution by inherited env.
    env.pop("OPENAI_API_KEY", None)
    env.pop("CODEX_API_KEY", None)
    return env


def verify_chatgpt_authentication() -> str:
    """Require the CLI's saved ChatGPT authentication, never API-key auth."""
    global _AUTH_BINARY
    binary = _codex_binary()
    with _AUTH_LOCK:
        if _AUTH_BINARY == binary:
            return binary
        try:
            result = subprocess.run(
                [binary, "login", "status"],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=15,
                check=False,
                env=_subprocess_env(),
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise CodexCLIBackendError(f"Unable to inspect Codex authentication: {error}") from error
        status = "\n".join((result.stdout or "", result.stderr or "")).strip()
        if result.returncode != 0 or "logged in using chatgpt" not in status.casefold():
            raise CodexCLIBackendError(
                "Codex CLI must be logged in using ChatGPT subscription access. "
                f"Current status: {status or 'unavailable'}"
            )
        _AUTH_BINARY = binary
        return binary


def _inner_response_schema(response_format: Mapping[str, Any] | None) -> Dict[str, Any] | None:
    if not isinstance(response_format, Mapping):
        return None
    json_schema = response_format.get("json_schema")
    if isinstance(json_schema, Mapping) and isinstance(json_schema.get("schema"), Mapping):
        return dict(json_schema["schema"])
    return None


def _chat_turn_schema(response_format=None) -> Dict[str, Any]:
    from copy import deepcopy
    from Agents.Crop_Protocol import ANSWER_PACKET_RESPONSE_FORMAT
    schema = deepcopy(ANSWER_PACKET_RESPONSE_FORMAT["json_schema"]["schema"])
    schema["properties"].update({
        "kind": {"type": "string", "enum": ["tool_calls", "answer"]},
        "tool_calls": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "name": {"type": "string"}, "arguments_json": {"type": "string"}},
            "required": ["id", "name", "arguments_json"], "additionalProperties": False}},
    })
    schema["required"] += ["kind", "tool_calls"]
    custom = _inner_response_schema(response_format)
    if custom is not None and response_format.get('json_schema', {}).get('name') != 'crop_answer_packet':
        props = {name: schema['properties'][name] for name in ['kind', 'tool_calls']}
        props['structured_answer'] = {'anyOf': [deepcopy(custom), {'type': 'null'}]}
        schema = {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}
    return schema


def _strip_json_fence(value: str) -> str:
    text = (value or "").strip()
    match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else text


def _run_structured(prompt: str, schema: Dict[str, Any], model: str) -> Dict[str, Any]:
    binary = verify_chatgpt_authentication()
    reasoning = _reasoning_effort()
    # Empty working directory reduces accidental context; this is not a private-data sandbox.
    # Never certify this backend as a blind benchmark boundary.
    if os.getenv("CROP_CHAT_BLIND_EVALUATION") == "1":
        raise CodexCLIBackendError("CLI isolation and hard token budget are unverified; use the API boundary for blind evaluation.")
    with tempfile.TemporaryDirectory(prefix="crop-codex-schema-") as temporary:
        schema_path = Path(temporary) / "output.schema.json"
        schema_path.write_text(json.dumps(schema, ensure_ascii=False), encoding="utf-8")
        command = [
            binary,
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--ignore-rules",
            "--sandbox",
            "read-only",
            "--model",
            model,
            "--config",
            f'model_reasoning_effort="{reasoning}"',
            "--cd",
            str(Path(temporary)),
            "--skip-git-repo-check",
            "--output-schema",
            str(schema_path),
            "-",
        ]
        try:
            result = subprocess.run(
                command,
                input=prompt,
                text=True,
                encoding="utf-8",   # the prompt and the reply are UTF-8 whatever the code page of the machine
                errors="replace",
                capture_output=True,
                timeout=_timeout_seconds(),
                check=False,
                env=_subprocess_env(),
            )
        except subprocess.TimeoutExpired as error:
            raise CodexCLIBackendError(
                f"Codex CLI exceeded the {_timeout_seconds()} second test timeout."
            ) from error
        except OSError as error:
            raise CodexCLIBackendError(f"Unable to launch Codex CLI: {error}") from error
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "unknown Codex CLI error").strip()[-4000:]
            raise CodexCLIBackendError(
                f"Codex CLI structured inference failed with exit {result.returncode}: {detail}"
            )
        try:
            parsed = json.loads(_strip_json_fence(result.stdout))
        except json.JSONDecodeError as error:
            detail = (result.stdout or "").strip()[-2000:]
            raise CodexCLIBackendError(
                f"Codex CLI did not return valid structured JSON: {detail}"
            ) from error
        if not isinstance(parsed, dict):
            raise CodexCLIBackendError("Codex CLI structured output must be a JSON object.")
        return parsed


def _tool_catalog(tools: List[Dict[str, Any]] | None) -> List[Dict[str, Any]]:
    catalog = []
    for tool in tools or []:
        function = tool.get("function") if isinstance(tool, dict) else None
        if not isinstance(function, dict):
            continue
        catalog.append({
            "name": function.get("name"),
            "description": function.get("description"),
            "parameters": function.get("parameters", {}),
        })
    return catalog


def _jsonable(value: Any) -> Any:
    """Convert SDK-compatible chat objects into plain JSON values.

    Crop Chat appends an assistant response object to the conversation before
    the next tool round. The OpenAI SDK accepts its own response models there,
    while the Codex CLI transport serializes the conversation explicitly.
    Keep that compatibility boundary recursive so tool calls and any future
    SDK-like message models cannot leak non-JSON objects into the prompt.
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        return _jsonable(model_dump(exclude_none=False))
    if isinstance(value, SimpleNamespace):
        return _jsonable(vars(value))
    raise CodexCLIBackendError(
        f"Unsupported non-JSON chat value: {type(value).__name__}."
    )


def create_chat_completion(
    *,
    model: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]] | None = None,
    tool_choice: Any = "auto",
    response_format: Mapping[str, Any] | None = None,
    max_completion_tokens: int | None = None,
) -> Any:
    """Return an OpenAI-like chat completion backed by a guarded Codex run."""
    selected_model = codex_model_name()
    if model != selected_model:
        raise CodexCLIBackendError(
            f"Codex backend model mismatch: caller={model!r}, configured={selected_model!r}."
        )

    direct_schema = _inner_response_schema(response_format) if not tools else None
    if direct_schema is not None:
        payload = {
            "mode": "structured_planner",
            "messages": _jsonable(messages),
            "max_completion_tokens_hint": max_completion_tokens,
        }
        prompt = (
            "Act only as a pure structured inference backend for the supplied conversation. "
            "Do not inspect files, run commands, browse, modify the repository, or answer outside the schema. "
            "Return the JSON object required by the output schema.\n\nINPUT:\n"
            + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        )
        parsed = _run_structured(prompt, direct_schema, selected_model)
        content = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
        message = SimpleNamespace(role="assistant", content=content, tool_calls=None)
        return SimpleNamespace(
            model=selected_model,
            choices=[SimpleNamespace(finish_reason="stop", message=message)],
            usage=None,
        )

    catalog = _tool_catalog(tools)
    payload = {
        "mode": "tool_calling_chat",
        "messages": _jsonable(messages),
        "available_tools": catalog,
        "tool_choice": _jsonable(tool_choice),
        "max_completion_tokens_hint": max_completion_tokens,
    }
    prompt = (
        "Act only as the language-model inference boundary inside an existing Crop Agent. "
        "Do not inspect files, run shell commands, browse, call tools yourself, modify the repository, or invent "
        "tool results. Choose exactly one of two actions: (1) kind=tool_calls and request only functions from "
        "available_tools, with each arguments_json containing one valid JSON object string; or (2) kind=answer "
        "and provide the final reply. If tool_choice forces a function, request that function. When the "
        "conversation requires a crop_answer_packet, populate reply_markdown, items, and numeric_claims exactly as instructed. "
        "For tool_calls, use an empty reply_markdown, empty items, and empty numeric_claims. For answer, use an empty tool_calls array.\n\n"
        "INPUT:\n" + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    )
    custom_answer = _inner_response_schema(response_format) is not None and response_format.get('json_schema', {}).get('name') != 'crop_answer_packet'
    if custom_answer:
        prompt += ('\nFor this output schema, use structured_answer=null with tool_calls. '
                   'For kind=answer, put the complete caller-required JSON in structured_answer and use tool_calls=[].')
    parsed = _run_structured(prompt, _chat_turn_schema(response_format), selected_model)
    kind = parsed.get("kind")
    if kind == "tool_calls":
        calls = []
        known_names = {item["name"] for item in catalog}
        for index, item in enumerate(parsed.get("tool_calls") or [], 1):
            name = str(item.get("name") or "")
            arguments = str(item.get("arguments_json") or "{}")
            if name not in known_names:
                raise CodexCLIBackendError(f"Codex requested an unavailable tool: {name!r}.")
            try:
                decoded_arguments = json.loads(arguments)
            except json.JSONDecodeError as error:
                raise CodexCLIBackendError(
                    f"Codex returned invalid arguments_json for {name!r}."
                ) from error
            if not isinstance(decoded_arguments, dict):
                raise CodexCLIBackendError(
                    f"Codex tool arguments for {name!r} must decode to an object."
                )
            calls.append(SimpleNamespace(
                id=str(item.get("id") or f"codex_tool_{index}"),
                type="function",
                function=SimpleNamespace(
                    name=name,
                    arguments=json.dumps(decoded_arguments, ensure_ascii=False, separators=(",", ":")),
                ),
            ))
        if not calls:
            raise CodexCLIBackendError("Codex selected tool_calls but returned no calls.")
        message = SimpleNamespace(role="assistant", content=None, tool_calls=calls)
        finish_reason = "tool_calls"
    elif kind == "answer":
        if custom_answer:
            from jsonschema import validate, ValidationError
            try:
                validate(parsed.get('structured_answer'), _inner_response_schema(response_format))
            except ValidationError as error:
                raise CodexCLIBackendError('Invalid structured answer: ' + error.message) from error
            message = SimpleNamespace(role='assistant', content=json.dumps(parsed['structured_answer'], ensure_ascii=False), tool_calls=None)
            return SimpleNamespace(model=selected_model,
                choices=[SimpleNamespace(finish_reason='stop', message=message)], usage=None)
        answer_packet = {
            "reply_markdown": str(parsed.get("reply_markdown") or ""),
            "items": list(parsed.get("items") or []),
            "numeric_claims": parsed.get("numeric_claims"),
        }
        if response_format:
            from Agents.Crop_Protocol import validate_answer_packet_protocol
            try:
                answer_packet = validate_answer_packet_protocol(answer_packet)
            except ValueError as error:
                raise CodexCLIBackendError(str(error)) from error
        content = (
            json.dumps(answer_packet, ensure_ascii=False, separators=(",", ":"))
            if response_format else answer_packet["reply_markdown"]
        )
        message = SimpleNamespace(role="assistant", content=content, tool_calls=None)
        finish_reason = "stop"
    else:
        raise CodexCLIBackendError(f"Codex returned an unknown turn kind: {kind!r}.")
    return SimpleNamespace(
        model=selected_model,
        choices=[SimpleNamespace(finish_reason=finish_reason, message=message)],
        usage=None,
    )


__all__ = [
    "BACKEND_ENV",
    "CODEX_BACKEND",
    "CODEX_MODEL_ENV",
    "CodexCLIBackendError",
    "OPENAI_BACKEND",
    "TEST_MODE_ENV",
    "USER_SUBSCRIPTION_ENV",
    "backend_name",
    "codex_model_name",
    "create_chat_completion",
    "verify_chatgpt_authentication",
]
