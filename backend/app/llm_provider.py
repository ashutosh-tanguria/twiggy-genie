"""Provider-independent LLM abstraction with bounded retries, optional fallback,
normalized errors, and live capability verification.

Supported providers:
- gemini (native Google GenAI SDK)
- openrouter (OpenAI-compatible API, default https://openrouter.ai/api/v1)
- groq (OpenAI-compatible API, default https://api.groq.com/openai/v1)
- openai (official OpenAI API)
- ollama (optional local dev, default http://localhost:11434/v1)
- openai_compatible (any custom OpenAI-compatible endpoint via LLM_BASE_URL)
"""

from __future__ import annotations

import asyncio
import json
import random
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from backend.app.config import (
    PROVIDER_DEFAULT_BASE_URLS,
    SUPPORTED_LLM_PROVIDERS,
    Settings,
    get_settings,
)


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[LLMToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    provider: str = ""
    fallback_used: bool = False
    retries: int = 0
    latency_ms: float = 0.0


@dataclass(frozen=True)
class LLMProviderConfig:
    provider: str
    model: str
    api_key: str
    base_url: str | None
    temperature: float
    max_tokens: int
    timeout_seconds: float
    max_retries: int


class LLMProviderError(RuntimeError):
    """Normalized, secret-free LLM provider error."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        provider: str = "",
        model: str = "",
        status_code: int | None = None,
        retryable: bool = False,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.provider = provider
        self.model = model
        self.status_code = status_code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


class ProviderCircuitBreaker:
    """Lightweight per-(provider, model) circuit breaker to avoid hammering failing endpoints.

    States:
    - CLOSED: normal operation.
    - OPEN: tripped after `failure_threshold` consecutive transient failures; skips primary for
      `cooldown_seconds` (routing directly to fallback if enabled, or fast-failing cleanly).
    - HALF_OPEN: after cooldown elapses, permits a single probe attempt to recover.
    """

    def __init__(self, failure_threshold: int = 4, cooldown_seconds: float = 30.0) -> None:
        self._threshold = max(2, failure_threshold)
        self._cooldown = max(5.0, cooldown_seconds)
        self._lock = threading.Lock()
        self._state: dict[str, dict[str, Any]] = {}

    def _entry(self, key: str) -> dict[str, Any]:
        entry = self._state.get(key)
        if entry is None:
            entry = {"failures": 0, "opened_until": 0.0, "trips": 0}
            self._state[key] = entry
        return entry

    def is_open(self, key: str) -> tuple[bool, float]:
        now = time.monotonic()
        with self._lock:
            entry = self._state.get(key)
            if not entry or entry["opened_until"] <= 0.0:
                return False, 0.0
            remaining = entry["opened_until"] - now
            if remaining > 0.0:
                return True, round(remaining, 1)
            # Cooldown expired -> transition to HALF_OPEN
            entry["opened_until"] = 0.0
            return False, 0.0

    def record_success(self, key: str) -> None:
        with self._lock:
            entry = self._entry(key)
            entry["failures"] = 0
            entry["opened_until"] = 0.0

    def record_transient_failure(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            entry = self._entry(key)
            entry["failures"] += 1
            if entry["failures"] >= self._threshold:
                entry["opened_until"] = now + self._cooldown
                entry["trips"] += 1
                return True
            return False

    def reset(self) -> None:
        with self._lock:
            self._state.clear()

    def snapshot(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            out: dict[str, Any] = {}
            for k, v in self._state.items():
                rem = max(0.0, round(v["opened_until"] - now, 1)) if v["opened_until"] > 0 else 0.0
                out[k] = {
                    "state": "OPEN" if rem > 0 else "CLOSED",
                    "consecutive_failures": v["failures"],
                    "cooldown_remaining_s": rem,
                    "trips": v["trips"],
                }
            return out


_circuit_breaker = ProviderCircuitBreaker(failure_threshold=4, cooldown_seconds=30.0)


def get_circuit_breaker_status() -> dict[str, Any]:
    return _circuit_breaker.snapshot()


def reset_circuit_breakers() -> None:
    _circuit_breaker.reset()


def sanitize_error_text(raw: str, secrets_to_redact: list[str] | None = None) -> str:
    """Remove any accidental API keys, bearer tokens, or long secrets from error messages."""
    text = raw or ""
    for sec in secrets_to_redact or []:
        if sec and len(sec) >= 6:
            text = text.replace(sec, "[REDACTED]")
    # Redact common key prefixes (AIza..., sk-..., gsk_..., or-...)
    text = re.sub(r"\b(?:AIza[0-9A-Za-z\-_]{12,}|sk-[0-9A-Za-z\-_]{10,}|gsk_[0-9A-Za-z\-_]{10,}|Bearer\s+\S+)\b", "[REDACTED]", text)
    return text[:400]


def resolve_provider_config(
    settings: Settings | None = None,
    *,
    fallback: bool = False,
) -> LLMProviderConfig:
    s = settings or get_settings()
    if fallback:
        provider = (s.llm_fallback_provider or "").strip().lower()
        model = (s.llm_fallback_model or "").strip()
        api_key = (s.llm_fallback_api_key or "").strip()
        raw_base = (s.llm_fallback_base_url or "").strip()
    else:
        provider = (s.llm_provider or "gemini").strip().lower()
        model = (s.llm_model or "").strip()
        api_key = (s.llm_api_key or "").strip()
        raw_base = (s.llm_base_url or "").strip()

    if provider not in SUPPORTED_LLM_PROVIDERS:
        raise LLMProviderError(
            "CONFIG_ERROR",
            f"Unsupported LLM_PROVIDER '{provider}'. Supported: {', '.join(SUPPORTED_LLM_PROVIDERS)}.",
            provider=provider,
            model=model,
            retryable=False,
        )

    if not model:
        raise LLMProviderError(
            "CONFIG_ERROR",
            f"Model ID is not configured for provider '{provider}'. Set LLM_MODEL in .env.",
            provider=provider,
            retryable=False,
        )

    # Local Ollama does not require a cloud API key; all other providers require one
    if provider == "ollama":
        effective_key = api_key or "ollama"
    else:
        if not api_key or api_key == "CHANGE_ME":
            env_hint = "LLM_FALLBACK_API_KEY" if fallback else "LLM_API_KEY"
            raise LLMProviderError(
                "CONFIG_ERROR",
                f"{env_hint} is not configured for provider '{provider}'. Set LLM_PROVIDER, LLM_MODEL, and {env_hint} in .env.",
                provider=provider,
                model=model,
                retryable=False,
            )
        effective_key = api_key

    base_url = raw_base or PROVIDER_DEFAULT_BASE_URLS.get(provider) or None
    if provider == "openai_compatible" and not base_url:
        raise LLMProviderError(
            "CONFIG_ERROR",
            "LLM_BASE_URL is required when LLM_PROVIDER=openai_compatible.",
            provider=provider,
            model=model,
            retryable=False,
        )

    return LLMProviderConfig(
        provider=provider,
        model=model,
        api_key=effective_key,
        base_url=base_url,
        temperature=float(s.llm_temperature),
        max_tokens=int(s.llm_max_tokens),
        timeout_seconds=float(s.llm_timeout_seconds),
        max_retries=max(0, min(int(s.llm_max_retries), 4)),
    )


def is_primary_llm_configured(settings: Settings | None = None) -> bool:
    try:
        resolve_provider_config(settings, fallback=False)
        return True
    except LLMProviderError:
        return False


def is_fallback_llm_configured(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    if not s.llm_fallback_enabled:
        return False
    try:
        resolve_provider_config(s, fallback=True)
        return True
    except LLMProviderError:
        return False


def _normalize_exception(exc: Exception, cfg: LLMProviderConfig) -> LLMProviderError:
    if isinstance(exc, LLMProviderError):
        return exc
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return LLMProviderError(
            "TIMEOUT",
            f"Provider '{cfg.provider}' ({cfg.model}) timed out after {cfg.timeout_seconds}s.",
            provider=cfg.provider,
            model=cfg.model,
            status_code=408,
            retryable=True,
        )

    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if not isinstance(status_code, int):
        status_code = None

    raw_msg = sanitize_error_text(str(exc), [cfg.api_key])
    lower = raw_msg.lower()

    if status_code in (401, 403) or any(k in lower for k in ("invalid api key", "unauthorized", "api_key_invalid", "permission denied")):
        return LLMProviderError(
            "AUTH_ERROR",
            f"Authentication failed for provider '{cfg.provider}' ({cfg.model}). Verify your API key and permissions.",
            provider=cfg.provider,
            model=cfg.model,
            status_code=status_code or 401,
            retryable=False,
        )

    if status_code == 429 or any(k in lower for k in ("rate limit", "too many requests", "resource_exhausted", "quota")):
        retry_after: float | None = None
        resp_obj = getattr(exc, "response", None)
        if resp_obj is not None and hasattr(resp_obj, "headers"):
            ra_hdr = resp_obj.headers.get("retry-after") or resp_obj.headers.get("Retry-After")
            if ra_hdr:
                try:
                    retry_after = max(0.5, min(float(ra_hdr), 5.0))
                except ValueError:
                    retry_after = None
        return LLMProviderError(
            "RATE_LIMIT",
            f"Rate limit or quota reached on provider '{cfg.provider}' ({cfg.model}).",
            provider=cfg.provider,
            model=cfg.model,
            status_code=429,
            retryable=True,
            retry_after_seconds=retry_after,
        )

    if any(k in lower for k in ("tool use", "tools is not supported", "does not support tools", "function calling is not supported", "tool_choice")):
        return LLMProviderError(
            "UNSUPPORTED_TOOLS",
            f"Model '{cfg.model}' on '{cfg.provider}' does not support native tool calling. Choose a tool-capable model.",
            provider=cfg.provider,
            model=cfg.model,
            status_code=status_code or 400,
            retryable=False,
        )

    if status_code is not None and status_code >= 500:
        return LLMProviderError(
            "UPSTREAM_ERROR",
            f"Provider '{cfg.provider}' returned upstream HTTP {status_code}: {raw_msg}",
            provider=cfg.provider,
            model=cfg.model,
            status_code=status_code,
            retryable=True,
        )

    if any(k in lower for k in ("connection", "connecterror", "temporarily unavailable", "overloaded", "service unavailable", "reset by peer")):
        return LLMProviderError(
            "UPSTREAM_ERROR",
            f"Provider '{cfg.provider}' is temporarily unavailable: {raw_msg}",
            provider=cfg.provider,
            model=cfg.model,
            status_code=status_code or 503,
            retryable=True,
        )

    return LLMProviderError(
        "PROVIDER_ERROR",
        f"Provider '{cfg.provider}' ({cfg.model}) error: {raw_msg}",
        provider=cfg.provider,
        model=cfg.model,
        status_code=status_code,
        retryable=False,
    )


def _sanitize_schema_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert JSON Schema nullable anyOf patterns into clean Gemini-compatible schemas."""
    if not isinstance(schema, dict):
        return schema
    cleaned: dict[str, Any] = {}
    if "anyOf" in schema:
        non_null = [s for s in schema["anyOf"] if s.get("type") != "null"]
        base = non_null[0] if non_null else {"type": "string"}
        cleaned.update(_sanitize_schema_for_gemini(base))
        if "description" in schema:
            cleaned["description"] = schema["description"]
        return cleaned

    for key, val in schema.items():
        if key in ("default", "title", "$defs", "additionalProperties"):
            continue
        if key == "properties" and isinstance(val, dict):
            cleaned["properties"] = {k: _sanitize_schema_for_gemini(v) for k, v in val.items()}
        elif key == "items" and isinstance(val, dict):
            cleaned["items"] = _sanitize_schema_for_gemini(val)
        else:
            cleaned[key] = val
    return cleaned


def _coerce_tool_arg_types(args: dict[str, Any]) -> dict[str, Any]:
    """Coerce common LLM JSON typing glitches (e.g. '2' -> 2, '4.5' -> 4.5, 'peanut' -> ['peanut'])."""
    int_fields = {
        "quantity", "max_price", "max_total", "max_eta_minutes",
        "spice_level", "min_spice_level", "max_spice_level", "limit",
    }
    float_fields = {"min_rating"}
    list_fields = {"exclude_allergens"}

    cleaned: dict[str, Any] = {}
    for k, v in args.items():
        if v is None:
            continue
        if k in int_fields and isinstance(v, str):
            m = re.search(r"-?\d+", v)
            cleaned[k] = int(m.group(0)) if m else v
        elif k in int_fields and isinstance(v, float) and not isinstance(v, bool):
            cleaned[k] = int(round(v))
        elif k in float_fields and isinstance(v, str):
            try:
                cleaned[k] = float(v.strip())
            except ValueError:
                cleaned[k] = v
        elif k in list_fields and isinstance(v, str):
            parts = [p.strip() for p in re.split(r"[,;]+", v) if p.strip()]
            cleaned[k] = parts
        else:
            cleaned[k] = v
    return cleaned


def _parse_tool_arguments(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, dict):
        return _coerce_tool_arg_types(raw_args)
    if isinstance(raw_args, str):
        text = raw_args.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
            return _coerce_tool_arg_types(parsed) if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            # Attempt recovery if model wrapped JSON in markdown fences or trailing text
            m = re.search(r"\{.*\}", text, re.S)
            if m:
                try:
                    parsed = json.loads(m.group(0))
                    return _coerce_tool_arg_types(parsed) if isinstance(parsed, dict) else {}
                except json.JSONDecodeError:
                    return {}
            return {}
    return {}


async def _invoke_gemini(
    cfg: LLMProviderConfig,
    system_prompt: str,
    messages: list[dict[str, Any]],
    tool_schemas: list[dict[str, Any]],
) -> LLMResponse:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=cfg.api_key)

    func_decls = [
        types.FunctionDeclaration(
            name=t["name"],
            description=t["description"],
            parameters=_sanitize_schema_for_gemini(t["parameters"]),
        )
        for t in tool_schemas
    ]

    contents: list[types.Content] = []
    for msg in messages:
        role = msg["role"]
        if role == "user":
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=msg["content"])]))
        elif role == "assistant":
            parts: list[types.Part] = []
            if msg.get("content"):
                parts.append(types.Part.from_text(text=msg["content"]))
            for tc in msg.get("tool_calls", []):
                parts.append(types.Part.from_function_call(name=tc["name"], args=tc["arguments"]))
            if parts:
                contents.append(types.Content(role="model", parts=parts))
        elif role == "tool":
            resp_obj = msg["result"] if isinstance(msg["result"], dict) else {"result": msg["result"]}
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_function_response(name=msg["name"], response=resp_obj)],
                )
            )

    config_kwargs: dict[str, Any] = {
        "system_instruction": system_prompt,
        "temperature": cfg.temperature,
        "max_output_tokens": cfg.max_tokens,
    }
    if func_decls:
        config_kwargs["tools"] = [types.Tool(function_declarations=func_decls)]
    config = types.GenerateContentConfig(**config_kwargs)

    def _sync_call():
        return client.models.generate_content(
            model=cfg.model,
            contents=contents,
            config=config,
        )

    t0 = time.perf_counter()
    response = await asyncio.wait_for(asyncio.to_thread(_sync_call), timeout=cfg.timeout_seconds)
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    text_parts: list[str] = []
    tool_calls: list[LLMToolCall] = []
    if response.candidates:
        cand = response.candidates[0]
        if cand.content and cand.content.parts:
            for idx, part in enumerate(cand.content.parts):
                if getattr(part, "thought", False):
                    continue  # Never expose hidden chain-of-thought
                if part.text:
                    text_parts.append(part.text)
                if part.function_call:
                    fc = part.function_call
                    args = dict(fc.args) if fc.args else {}
                    tool_calls.append(LLMToolCall(id=f"call_{idx}_{fc.name}", name=fc.name, arguments=args))

    usage = getattr(response, "usage_metadata", None)
    return LLMResponse(
        text="".join(text_parts).strip(),
        tool_calls=tool_calls,
        input_tokens=int(getattr(usage, "prompt_token_count", 0) or 0),
        output_tokens=int(getattr(usage, "candidates_token_count", 0) or 0),
        model=cfg.model,
        provider=cfg.provider,
        latency_ms=latency_ms,
    )


async def _invoke_openai_compatible(
    cfg: LLMProviderConfig,
    system_prompt: str,
    messages: list[dict[str, Any]],
    tool_schemas: list[dict[str, Any]],
) -> LLMResponse:
    from openai import AsyncOpenAI

    extra_headers: dict[str, str] = {}
    if cfg.provider == "openrouter":
        extra_headers["HTTP-Referer"] = "https://github.com/ashutosh-tanguria/twiggy-genie"
        extra_headers["X-Title"] = "Twiggy Genie"

    client = AsyncOpenAI(
        api_key=cfg.api_key,
        base_url=cfg.base_url,
        timeout=cfg.timeout_seconds,
        max_retries=0,  # Retries handled deterministically by our bounded retry layer
        default_headers=extra_headers or None,
    )

    oai_messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for msg in messages:
        role = msg["role"]
        if role == "user":
            oai_messages.append({"role": "user", "content": msg["content"]})
        elif role == "assistant":
            entry: dict[str, Any] = {"role": "assistant", "content": msg.get("content") or ""}
            if msg.get("tool_calls"):
                entry["tool_calls"] = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": json.dumps(tc["arguments"])},
                    }
                    for tc in msg["tool_calls"]
                ]
            oai_messages.append(entry)
        elif role == "tool":
            oai_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": msg["tool_call_id"],
                    "name": msg["name"],
                    "content": json.dumps(msg["result"]),
                }
            )

    kwargs: dict[str, Any] = {
        "model": cfg.model,
        "messages": oai_messages,
        "temperature": cfg.temperature,
        "max_tokens": cfg.max_tokens,
    }
    if tool_schemas:
        kwargs["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["parameters"],
                },
            }
            for t in tool_schemas
        ]
        kwargs["tool_choice"] = "auto"

    t0 = time.perf_counter()
    try:
        resp = await asyncio.wait_for(
            client.chat.completions.create(**kwargs),
            timeout=cfg.timeout_seconds,
        )
    finally:
        await client.close()
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    if not resp.choices:
        raise LLMProviderError(
            "UPSTREAM_ERROR",
            f"Provider '{cfg.provider}' returned empty choices.",
            provider=cfg.provider,
            model=cfg.model,
            retryable=True,
        )

    choice = resp.choices[0].message
    tool_calls: list[LLMToolCall] = []
    for tc in choice.tool_calls or []:
        args = _parse_tool_arguments(tc.function.arguments)
        tool_calls.append(LLMToolCall(id=tc.id, name=tc.function.name, arguments=args))

    usage = resp.usage
    return LLMResponse(
        text=(choice.content or "").strip(),
        tool_calls=tool_calls,
        input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
        output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        model=cfg.model,
        provider=cfg.provider,
        latency_ms=latency_ms,
    )


async def _invoke_single_provider(
    cfg: LLMProviderConfig,
    system_prompt: str,
    messages: list[dict[str, Any]],
    tool_schemas: list[dict[str, Any]],
) -> LLMResponse:
    if cfg.provider == "gemini":
        return await _invoke_gemini(cfg, system_prompt, messages, tool_schemas)
    return await _invoke_openai_compatible(cfg, system_prompt, messages, tool_schemas)


async def invoke_with_retry_and_fallback(
    system_prompt: str,
    messages: list[dict[str, Any]],
    tool_schemas: list[dict[str, Any]],
    *,
    settings: Settings | None = None,
    single_invoker=_invoke_single_provider,
) -> LLMResponse:
    """Invoke configured LLM provider with bounded exponential backoff retries and optional fallback.

    Fallback only activates when `LLM_FALLBACK_ENABLED=true`, fallback config is valid,
    and primary failed with a retryable transient error (429/5xx/timeout/network).
    """
    s = settings or get_settings()
    primary_cfg = resolve_provider_config(s, fallback=False)
    primary_key = f"{primary_cfg.provider}:{primary_cfg.model}"

    last_err: LLMProviderError | None = None
    retries_used = 0

    circuit_open, cooldown_rem = _circuit_breaker.is_open(primary_key)
    if circuit_open:
        last_err = LLMProviderError(
            "CIRCUIT_OPEN",
            f"Primary provider '{primary_cfg.provider}' ({primary_cfg.model}) is in cooldown ({cooldown_rem}s remaining) after repeated transient failures.",
            provider=primary_cfg.provider,
            model=primary_cfg.model,
            status_code=503,
            retryable=True,
        )
    else:
        for attempt in range(primary_cfg.max_retries + 1):
            try:
                resp = await single_invoker(primary_cfg, system_prompt, messages, tool_schemas)
                _circuit_breaker.record_success(primary_key)
                resp.retries = retries_used
                resp.fallback_used = False
                if not resp.provider:
                    resp.provider = primary_cfg.provider
                if not resp.model:
                    resp.model = primary_cfg.model
                return resp
            except Exception as exc:
                norm_err = _normalize_exception(exc, primary_cfg)
                last_err = norm_err
                if norm_err.retryable:
                    _circuit_breaker.record_transient_failure(primary_key)
                if not norm_err.retryable or attempt >= primary_cfg.max_retries:
                    break
                retries_used += 1
                backoff = (
                    norm_err.retry_after_seconds
                    if norm_err.retry_after_seconds is not None
                    else min(4.0, (0.4 * (2**attempt)) + random.uniform(0.0, 0.25))
                )
                await asyncio.sleep(backoff)

    # Optional explicitly enabled fallback on transient failures ONLY
    if last_err is not None and last_err.retryable and is_fallback_llm_configured(s):
        fb_cfg = resolve_provider_config(s, fallback=True)
        fb_key = f"{fb_cfg.provider}:{fb_cfg.model}"
        try:
            resp = await single_invoker(fb_cfg, system_prompt, messages, tool_schemas)
            _circuit_breaker.record_success(fb_key)
            resp.retries = retries_used
            resp.fallback_used = True
            if not resp.provider:
                resp.provider = fb_cfg.provider
            if not resp.model:
                resp.model = fb_cfg.model
            return resp
        except Exception as fb_exc:
            fb_err = _normalize_exception(fb_exc, fb_cfg)
            if fb_err.retryable:
                _circuit_breaker.record_transient_failure(fb_key)
            raise LLMProviderError(
                fb_err.code,
                f"Primary ({primary_cfg.provider}/{primary_cfg.model}) failed: {last_err.message} | "
                f"Fallback ({fb_cfg.provider}/{fb_cfg.model}) also failed: {fb_err.message}",
                provider=fb_cfg.provider,
                model=fb_cfg.model,
                status_code=fb_err.status_code,
                retryable=fb_err.retryable,
            ) from fb_exc

    assert last_err is not None
    raise last_err


async def verify_provider_capabilities(
    settings: Settings | None = None,
    *,
    fallback: bool = False,
) -> dict[str, Any]:
    """Validate that the configured provider & model support text, native tool calling,
    structured JSON arguments, and multi-turn tool result handling.
    """
    cfg = resolve_provider_config(settings, fallback=fallback)
    checks: dict[str, Any] = {
        "provider": cfg.provider,
        "model": cfg.model,
        "base_url": cfg.base_url or "(native SDK default)",
        "basic_response": False,
        "native_tool_calling": False,
        "structured_json_args": False,
        "tool_result_multiturn": False,
        "token_usage_reported": False,
        "latency_ms": {},
        "errors": [],
    }

    # Check 1: Basic text response
    try:
        r1 = await _invoke_single_provider(
            cfg,
            "Reply briefly in one short sentence.",
            [{"role": "user", "content": "Say hello from Twiggy Genie."}],
            [],
        )
        checks["basic_response"] = bool(r1.text)
        checks["latency_ms"]["basic"] = r1.latency_ms
        if r1.input_tokens > 0 or r1.output_tokens > 0:
            checks["token_usage_reported"] = True
    except Exception as exc:
        err = _normalize_exception(exc, cfg)
        checks["errors"].append({"step": "basic_response", "code": err.code, "message": err.message})
        checks["ok"] = False
        return checks

    # Check 2: Native tool calling + structured JSON arguments
    probe_tool = [
        {
            "name": "probe_search",
            "description": "Search vegetarian dishes under a budget in a city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Food item"},
                    "max_price": {"type": "integer", "description": "Maximum price in INR"},
                },
                "required": ["query", "max_price"],
            },
        }
    ]
    try:
        r2 = await _invoke_single_provider(
            cfg,
            "You MUST call the probe_search tool before answering.",
            [{"role": "user", "content": "Find masala dosa under 250 rupees."}],
            probe_tool,
        )
        checks["latency_ms"]["tool_call"] = r2.latency_ms
        if r2.tool_calls:
            tc = r2.tool_calls[0]
            checks["native_tool_calling"] = tc.name == "probe_search"
            checks["structured_json_args"] = (
                isinstance(tc.arguments, dict)
                and "query" in tc.arguments
                and isinstance(tc.arguments.get("max_price"), (int, float))
            )
            # Check 3: Multi-turn tool result processing
            r3 = await _invoke_single_provider(
                cfg,
                "Use the tool result to answer in one sentence mentioning the dish name and price.",
                [
                    {"role": "user", "content": "Find masala dosa under 250 rupees."},
                    {
                        "role": "assistant",
                        "content": r2.text,
                        "tool_calls": [{"id": tc.id, "name": tc.name, "arguments": tc.arguments}],
                    },
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "result": {"ok": True, "dishes": [{"dish_id": "D0001", "name": "Mysore Masala Dosa", "price": 220}]},
                    },
                ],
                probe_tool,
            )
            checks["latency_ms"]["tool_result"] = r3.latency_ms
            checks["tool_result_multiturn"] = "dosa" in r3.text.lower() and "220" in r3.text
            if r3.input_tokens > 0 or r3.output_tokens > 0:
                checks["token_usage_reported"] = True
        else:
            checks["errors"].append(
                {
                    "step": "native_tool_calling",
                    "code": "NO_TOOL_CALL_EMITTED",
                    "message": "Model returned text instead of calling the probe tool.",
                }
            )
    except Exception as exc:
        err = _normalize_exception(exc, cfg)
        checks["errors"].append({"step": "tool_calling", "code": err.code, "message": err.message})

    checks["ok"] = bool(
        checks["basic_response"]
        and checks["native_tool_calling"]
        and checks["structured_json_args"]
        and checks["tool_result_multiturn"]
    )
    return checks
