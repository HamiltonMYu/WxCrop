"""Unified LLM client — switch provider via config.py CONFIG["LLM_PROVIDER"].

Supported providers:
  "openai"      — OpenAI API (requires OPENAI_API_KEY)
  "anthropic"   — Anthropic API (requires ANTHROPIC_API_KEY)
  "claudecode"  — Claude Code CLI subprocess (requires `claude` in PATH,
                  authenticated via `claude login` with Pro/Max subscription,
                  no API key needed)

Primary entry-points:
  call_llm(messages, system=None, model=None) -> str
  call_llm_simple(prompt, system=None, model=None) -> str
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import Any, Dict, List, Optional

try:
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv())
except ImportError:
    pass


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------

def _get_config() -> Dict[str, Any]:
    try:
        from config import CONFIG
        return CONFIG
    except Exception:
        return {}


def get_provider() -> str:
    """Return the active LLM provider name (lower-cased)."""
    cfg = _get_config()
    return str(cfg.get("LLM_PROVIDER", os.getenv("LLM_PROVIDER", "openai"))).lower().strip()


def get_default_model(provider: Optional[str] = None) -> str:
    """Return the default model name for the given provider (or active provider)."""
    p = (provider or get_provider()).lower()
    cfg = _get_config()
    if p == "anthropic":
        return str(cfg.get("ANTHROPIC_MODEL", os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")))
    if p == "claudecode":
        # claude CLI picks the model from its own config; model arg is ignored.
        return "claude-code"
    # openai fallback
    return str(cfg.get("OPENAI_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o")))


def is_available(provider: Optional[str] = None) -> bool:
    """Return True if the active provider's API key and package are present."""
    p = (provider or get_provider()).lower()
    if p == "claudecode":
        return shutil.which("claude") is not None
    if p == "anthropic":
        if not os.getenv("ANTHROPIC_API_KEY"):
            return False
        try:
            import anthropic  # noqa: F401
            return True
        except ImportError:
            return False
    # openai
    if not os.getenv("OPENAI_API_KEY"):
        return False
    try:
        import openai  # noqa: F401
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------------------
# OpenAI backend
# ---------------------------------------------------------------------------

def _call_openai(
    messages: List[Dict[str, str]],
    system: Optional[str],
    model: str,
) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not found. Set it in your .env file.")
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("openai package not installed: pip install openai") from exc

    client = OpenAI(api_key=api_key)
    input_messages: List[Dict[str, str]] = []
    if system:
        input_messages.append({"role": "system", "content": system})
    input_messages.extend(messages)

    from pipeline_cost_guard import guarded_responses_create

    response = guarded_responses_create(
        client,
        model=model,
        input=input_messages,
        max_output_tokens=max(
            1,
            int(os.getenv("PIPELINE_DEFAULT_MAX_OUTPUT_TOKENS", "4096")),
        ),
    )
    return str(response.output_text or "").strip()


# ---------------------------------------------------------------------------
# Anthropic backend
# ---------------------------------------------------------------------------

def _call_anthropic(
    messages: List[Dict[str, str]],
    system: Optional[str],
    model: str,
) -> str:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not found. Set it in your .env file.")
    try:
        import anthropic
    except ImportError as exc:
        raise RuntimeError("anthropic package not installed: pip install anthropic") from exc

    cfg = _get_config()
    max_tokens = int(cfg.get("RESERVED_OUTPUT_TOKENS", 4096))
    # Clamp to a safe value if not configured
    if max_tokens <= 0:
        max_tokens = 4096

    client = anthropic.Anthropic(api_key=api_key)
    kwargs: Dict[str, Any] = dict(
        model=model,
        max_tokens=max_tokens,
        messages=messages,
    )
    if system:
        kwargs["system"] = system

    # The same aggregate ledger protects alternate paid providers. Unknown or
    # newly configured models use deliberately conservative fallback rates.
    from pipeline_cost_guard import guarded_paid_callable
    response = guarded_paid_callable(
        lambda: client.messages.create(**kwargs),
        endpoint="anthropic.messages",
        model=model,
        input_payload={"system": system, "messages": messages},
        max_output_tokens=max_tokens,
    )
    return str(response.content[0].text or "").strip()


# ---------------------------------------------------------------------------
# Claude Code CLI backend
# ---------------------------------------------------------------------------

def _call_claudecode(
    messages: List[Dict[str, str]],
    system: Optional[str],
    model: str,  # ignored — CLI uses its own model config
) -> str:
    """Call the `claude` CLI in non-interactive mode (-p).

    Concatenates system prompt + conversation turns into a single prompt
    string, then calls:
        claude -p "<prompt>" --output-format json
    and extracts the result field from the JSON response.

    Requires `claude` to be in PATH and authenticated via `claude login`.
    The ANTHROPIC_API_KEY env var must NOT be set, otherwise the CLI will
    bill against the API instead of the subscription.
    """
    if not shutil.which("claude"):
        raise RuntimeError(
            "'claude' CLI not found in PATH. "
            "Install Claude Code: https://claude.ai/code"
        )

    # Build a single prompt string from system + messages.
    parts: List[str] = []
    if system:
        parts.append(f"[System]\n{system}\n")
    for msg in messages:
        role = str(msg.get("role", "user")).capitalize()
        content = str(msg.get("content", ""))
        parts.append(f"[{role}]\n{content}")
    prompt = "\n\n".join(parts)

    env = os.environ.copy()
    # Remove API key so the CLI uses the subscription, not the API.
    env.pop("ANTHROPIC_API_KEY", None)

    try:
        proc = subprocess.run(
            ["claude", "-p", prompt, "--output-format", "json"],
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("claude CLI timed out after 300s")
    except FileNotFoundError:
        raise RuntimeError("'claude' CLI not found in PATH")

    if proc.returncode != 0:
        stderr = (proc.stderr or "").strip()
        raise RuntimeError(f"claude CLI exited with code {proc.returncode}: {stderr}")

    stdout = (proc.stdout or "").strip()
    if not stdout:
        raise RuntimeError("claude CLI returned empty output")

    # Parse JSON response: {"type": "result", "result": "...", ...}
    try:
        data = json.loads(stdout)
        result = data.get("result") or data.get("content") or data.get("text") or ""
        return str(result).strip()
    except json.JSONDecodeError:
        # Fallback: return raw stdout if JSON parsing fails
        return stdout


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def call_llm(
    messages: List[Dict[str, str]],
    system: Optional[str] = None,
    model: Optional[str] = None,
    provider: Optional[str] = None,
) -> str:
    """Call the configured LLM and return the response text.

    Args:
        messages: Conversation turns — list of {"role": "user"|"assistant", "content": "..."}.
        system:   Optional system prompt (passed natively for both providers).
        model:    Override the default model for this call.
        provider: Override the active provider for this call ("openai" | "anthropic").

    Returns:
        The model's text response as a plain string.
    """
    p = (provider or get_provider()).lower()
    m = model or get_default_model(p)

    if p == "anthropic":
        return _call_anthropic(messages, system, m)
    if p == "openai":
        return _call_openai(messages, system, m)
    if p == "claudecode":
        return _call_claudecode(messages, system, m)

    raise ValueError(
        f"Unknown LLM provider: {p!r}. "
        f"Set CONFIG['LLM_PROVIDER'] to 'openai', 'anthropic', or 'claudecode'."
    )


def call_llm_simple(
    prompt: str,
    system: Optional[str] = None,
    model: Optional[str] = None,
    provider: Optional[str] = None,
) -> str:
    """Convenience wrapper for a single user prompt.

    Equivalent to call_llm([{"role": "user", "content": prompt}], ...).
    """
    return call_llm(
        messages=[{"role": "user", "content": prompt}],
        system=system,
        model=model,
        provider=provider,
    )
