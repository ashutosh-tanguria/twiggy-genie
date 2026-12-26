"""Production observability & OpenTelemetry-compatible lightweight telemetry.

Captures non-sensitive operational metrics strictly from actual execution:
- API request counts, error rates, mean & P95 latency
- Agent execution latency & time-to-first-meaningful-response (TTFR)
- Provider failures, tool-call failures, confirmation rejections, idempotent replays
- Active SSE connections & database connectivity health

Privacy & security invariant:
- Never logs or records sensitive prompts, order items, precise addresses/coordinates,
  credentials, bearer tokens, or private profile fields.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections import deque
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace

logger = logging.getLogger("twiggy_genie.ops")
tracer = trace.get_tracer("twiggy-genie-api", "3.0.1")

_REDACT_PATTERNS = [
    (re.compile(r"Bearer\s+[A-Za-z0-9\-_\.=]+", re.I), "Bearer [REDACTED]"),
    (re.compile(r"(?:sk-or-v1-|sk-[A-Za-z0-9]|AIzaSy|gsk_)[A-Za-z0-9\-_]{8,}"), "[REDACTED_KEY]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]


def redact_log_text(text: str) -> str:
    out = str(text or "")
    for pat, repl in _REDACT_PATTERNS:
        out = pat.sub(repl, out)
    return out


def log_structured_event(event: str, **fields: Any) -> None:
    """Emit a single-line redacted JSON operational log entry."""
    safe: dict[str, Any] = {
        "ts": datetime.now(UTC).isoformat(),
        "event": event,
    }
    blocked_keys = {"password", "token", "authorization", "api_key", "address", "lat", "lng", "email", "prompt"}
    for k, v in fields.items():
        if k.lower() in blocked_keys:
            continue
        safe[k] = redact_log_text(v) if isinstance(v, str) else v
    logger.info(json.dumps(safe, separators=(",", ":"), default=str))


class _MetricsStore:
    def __init__(self, max_samples: int = 500) -> None:
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self._api_latencies: deque[float] = deque(maxlen=max_samples)
        self._agent_latencies: deque[float] = deque(maxlen=max_samples)
        self._ttfr_latencies: deque[float] = deque(maxlen=max_samples)
        self._counters: dict[str, int] = {
            "api_requests_total": 0,
            "api_errors_4xx": 0,
            "api_errors_5xx": 0,
            "agent_turns_total": 0,
            "provider_failures_total": 0,
            "tool_failures_total": 0,
            "confirmation_rejections_total": 0,
            "idempotent_replays_total": 0,
            "mcp_requests_total": 0,
            "mcp_scope_denials_total": 0,
            "recovery_events_total": 0,
        }
        self._active_sse: int = 0

    def record_api_request(self, duration_ms: float, status_code: int) -> None:
        with self._lock:
            self._counters["api_requests_total"] += 1
            if 400 <= status_code < 500:
                self._counters["api_errors_4xx"] += 1
            elif status_code >= 500:
                self._counters["api_errors_5xx"] += 1
            self._api_latencies.append(round(duration_ms, 2))

    def record_agent_turn(self, duration_ms: float, ttfr_ms: float | None = None) -> None:
        with self._lock:
            self._counters["agent_turns_total"] += 1
            self._agent_latencies.append(round(duration_ms, 2))
            if ttfr_ms is not None and ttfr_ms >= 0:
                self._ttfr_latencies.append(round(ttfr_ms, 2))

    def inc(self, counter_name: str, delta: int = 1) -> None:
        with self._lock:
            self._counters[counter_name] = self._counters.get(counter_name, 0) + delta

    def sse_opened(self) -> None:
        with self._lock:
            self._active_sse += 1

    def sse_closed(self) -> None:
        with self._lock:
            self._active_sse = max(0, self._active_sse - 1)

    @staticmethod
    def _summarize(samples: deque[float]) -> dict[str, float | int]:
        if not samples:
            return {"count": 0, "mean_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0}
        ordered = sorted(samples)
        n = len(ordered)
        p95 = ordered[min(n - 1, int(round(0.95 * (n - 1))))]
        p99 = ordered[min(n - 1, int(round(0.99 * (n - 1))))]
        return {
            "count": n,
            "mean_ms": round(sum(ordered) / n, 2),
            "p95_ms": round(p95, 2),
            "p99_ms": round(p99, 2),
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            total = self._counters["api_requests_total"]
            err5 = self._counters["api_errors_5xx"]
            return {
                "uptime_seconds": round(time.monotonic() - self._started_at, 1),
                "counters": dict(self._counters),
                "active_sse_connections": self._active_sse,
                "api_error_rate_5xx_pct": round((err5 / total) * 100.0, 2) if total else 0.0,
                "api_latency": self._summarize(self._api_latencies),
                "agent_latency": self._summarize(self._agent_latencies),
                "time_to_first_response": self._summarize(self._ttfr_latencies),
            }

    def reset(self) -> None:
        with self._lock:
            self._api_latencies.clear()
            self._agent_latencies.clear()
            self._ttfr_latencies.clear()
            for k in list(self._counters.keys()):
                self._counters[k] = 0
            self._active_sse = 0


metrics = _MetricsStore()
