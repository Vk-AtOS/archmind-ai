"""Structured logs, request ids and metrics (ARCH-95). Standard library only.

Rules: log the route template, never the URL or query string; never log request bodies, headers or
cookies; e-mail addresses and secret-looking values are scrubbed from anything that is logged."""

import contextvars
import json
import logging
import os
import re
import secrets
import threading
import time
import uuid
from collections import defaultdict
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_SECRET = re.compile(
    r"(?i)\b(password|passwd|token|secret|authorization|cookie|api[_-]?key)\b(\s*[=:]\s*)\S+"
)
_API_KEY = re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}")  # Anthropic key shapes (ARCH-201)
_SENSITIVE_KEYS = ("password", "token", "secret", "authorization", "cookie", "email", "body")

# One mutable dict per request: sync route handlers run in a thread pool on a copy of the context,
# so values are bound by mutating this shared dict rather than by setting new context values.
_ctx: contextvars.ContextVar[dict[str, str] | None] = contextvars.ContextVar("archmind_ctx", default=None)


def new_request_id() -> str:
    return uuid.uuid4().hex


def bind(**ids: object) -> None:
    """Attach organisation / user ids (or a job id) to every later log line of this request."""
    ctx = _ctx.get()
    if ctx is not None:
        ctx.update({k: str(v) for k, v in ids.items()})


def request_id() -> str | None:
    ctx = _ctx.get()
    return ctx.get("request_id") if ctx else None


def scrub(text: str) -> str:
    """Also removes the configured Anthropic key wherever it appears, whatever its shape (ARCH-201)."""
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if len(key) >= 8:
        text = text.replace(key, "[redacted]")
    return _SECRET.sub(r"\1\2[redacted]", _API_KEY.sub("[redacted]", _EMAIL.sub("[email]", text)))


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Extra fields passed as `extra={"fields": {...}}` are included, with
    sensitive keys masked and string values scrubbed."""

    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": scrub(record.getMessage()),
        }
        out.update(_ctx.get() or {})
        for k, v in (getattr(record, "fields", None) or {}).items():
            masked = any(s in k.lower() for s in _SENSITIVE_KEYS)
            out[k] = "[redacted]" if masked else scrub(v) if isinstance(v, str) else v
        if record.exc_info:
            out["exc"] = scrub(self.formatException(record.exc_info))
        return json.dumps(out, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    if any(isinstance(h.formatter, JsonFormatter) for h in root.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level.upper())


class Metrics:
    """In-process counters and latency sums, rendered in the Prometheus text format. Per worker process:
    sum across processes when scraping."""

    BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.requests: dict[tuple[str, str, int], int] = defaultdict(int)
            self.latency_sum: dict[tuple[str, str], float] = defaultdict(float)
            self.latency_count: dict[tuple[str, str], int] = defaultdict(int)
            self.latency_buckets: dict[tuple[str, str, float], int] = defaultdict(int)
            self.jobs: dict[str, int] = defaultdict(int)

    def observe_request(self, method: str, route: str, status: int, seconds: float) -> None:
        with self._lock:
            self.requests[(method, route, status)] += 1
            self.latency_sum[(method, route)] += seconds
            self.latency_count[(method, route)] += 1
            for b in self.BUCKETS:
                if seconds <= b:
                    self.latency_buckets[(method, route, b)] += 1

    def job_state(self, state: str) -> None:
        """Count a job entering a state (started, retrying, succeeded, failed)."""
        with self._lock:
            self.jobs[state] += 1

    def render(self) -> str:
        with self._lock:
            lines = ["# TYPE archmind_http_requests_total counter"]
            for (m, r, s), n in sorted(self.requests.items()):
                lines.append(f'archmind_http_requests_total{{method="{m}",route="{r}",status="{s}"}} {n}')
            lines.append("# TYPE archmind_http_request_seconds histogram")
            for (m, r), n in sorted(self.latency_count.items()):
                for b in self.BUCKETS:
                    c = self.latency_buckets[(m, r, b)]
                    lines.append(
                        f'archmind_http_request_seconds_bucket{{method="{m}",route="{r}",le="{b}"}} {c}'
                    )
                lines.append(
                    f'archmind_http_request_seconds_bucket{{method="{m}",route="{r}",le="+Inf"}} {n}'
                )
                total = self.latency_sum[(m, r)]
                lines.append(f'archmind_http_request_seconds_sum{{method="{m}",route="{r}"}} {total:.6f}')
                lines.append(f'archmind_http_request_seconds_count{{method="{m}",route="{r}"}} {n}')
            lines.append("# TYPE archmind_jobs_total counter")
            for state, n in sorted(self.jobs.items()):
                lines.append(f'archmind_jobs_total{{state="{state}"}} {n}')
        return "\n".join(lines) + "\n"


metrics = Metrics()
_log = logging.getLogger("archmind.request")


class RequestContextMiddleware:
    """Pure ASGI middleware: request id in and out, one log line and one metric sample per request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = dict(scope["headers"]).get(REQUEST_ID_HEADER.lower().encode(), b"").decode("latin-1")
        rid = incoming if _VALID_ID.match(incoming) else new_request_id()
        token = _ctx.set({"request_id": rid})
        status = 500
        start = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", []).append((REQUEST_ID_HEADER.lower().encode(), rid.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as e:
            _log.error("unhandled error: %s", type(e).__name__, exc_info=True)
            raise
        finally:
            seconds = time.perf_counter() - start
            route = getattr(scope.get("route"), "path", None) or "unmatched"
            method = scope["method"]
            if route != "/metrics":
                metrics.observe_request(method, route, status, seconds)
            _log.info(
                "request",
                extra={
                    "fields": {
                        "method": method,
                        "route": route,
                        "status": status,
                        "duration_ms": round(seconds * 1000, 2),
                    }
                },
            )
            _ctx.reset(token)


def metrics_authorised(header: str | None, expected: str) -> bool:
    """/metrics is off unless a token is configured, and then needs `Authorization: Bearer <token>`."""
    if not expected or not header:
        return False
    return secrets.compare_digest(header, f"Bearer {expected}")
