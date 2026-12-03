import io
import json
import logging
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from archmind import obs
from archmind.config import settings
from archmind.main import app
from tests.test_api import PW, org_admin


@pytest.fixture()
def logs() -> Iterator[io.StringIO]:
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    h.setFormatter(obs.JsonFormatter())
    root = logging.getLogger()
    root.addHandler(h)
    # The migrations' env.py calls logging.config.fileConfig, which disables loggers that exist at
    # that moment. That only happens in-process in tests, so switch ours back on here.
    logging.getLogger("archmind.request").disabled = False
    old = root.level
    root.setLevel(logging.INFO)
    yield buf
    root.removeHandler(h)
    root.setLevel(old)


def lines(buf: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(x) for x in buf.getvalue().splitlines() if x.startswith("{")]


def test_request_id_is_generated_echoed_and_logged(logs: io.StringIO) -> None:
    r = TestClient(app).get("/api/v1/health")
    rid = r.headers["x-request-id"]
    assert len(rid) == 32
    req = [x for x in lines(logs) if x["msg"] == "request"][-1]
    assert req["request_id"] == rid and req["status"] == 200 and req["route"] == "/api/v1/health"
    assert isinstance(req["duration_ms"], float)


def test_incoming_request_id_is_kept_and_bad_ones_replaced() -> None:
    c = TestClient(app)
    kept = c.get("/api/v1/health", headers={"X-Request-ID": "trace-abc.1"})
    assert kept.headers["x-request-id"] == "trace-abc.1"
    bad = c.get("/api/v1/health", headers={"X-Request-ID": "has space"}).headers["x-request-id"]
    assert bad != "has space" and len(bad) == 32


def test_org_and_user_ids_logged_but_no_secrets(client: TestClient, logs: io.StringIO) -> None:
    a, email = org_admin(client)
    me = a.get("/api/v1/me").json()
    a.post("/api/v1/auth/login", json={"email": email, "password": "wrong-" + PW})
    a.post("/api/v1/auth/login", json={"email": "someone@example.org", "password": "hunter2-secret"})
    out = logs.getvalue()
    mine = [x for x in lines(logs) if x.get("route") == "/api/v1/me"][-1]
    assert mine["user_id"] == me["id"] and "org_id" in mine
    cookie = a.cookies.get("am_session")
    for secret in (email, "someone@example.org", PW, "hunter2-secret", cookie):
        assert secret and secret not in out


def test_scrub_masks_emails_and_secret_values_in_messages_and_fields() -> None:
    rec = logging.LogRecord("t", logging.INFO, "", 0, "user a.b@x.com password=abc token: xyz", None, None)
    rec.fields = {"email": "a@b.co", "note": "mail me at q@r.in", "password": "p", "n": 3}  # type: ignore[attr-defined]
    d = json.loads(obs.JsonFormatter().format(rec))
    assert "a.b@x.com" not in json.dumps(d) and "abc" not in d["msg"] and "xyz" not in d["msg"]
    assert d["email"] == "[redacted]" and d["password"] == "[redacted]" and d["n"] == 3
    assert "q@r.in" not in d["note"]


def test_unhandled_error_is_logged_with_scrubbed_traceback(logs: io.StringIO) -> None:
    boom = FastAPI()
    boom.add_middleware(obs.RequestContextMiddleware)

    @boom.get("/x")
    def x() -> None:
        raise RuntimeError("failed for leak@example.com")

    with pytest.raises(RuntimeError):
        TestClient(boom).get("/x")
    out = logs.getvalue()
    assert "leak@example.com" not in out and "unhandled error" in out
    assert [x for x in lines(logs) if x["msg"] == "request"][-1]["status"] == 500


def test_metrics_disabled_without_token_and_protected_with_one(monkeypatch: pytest.MonkeyPatch) -> None:
    c = TestClient(app)
    monkeypatch.setattr(settings, "metrics_token", "")
    assert c.get("/metrics").status_code == 404
    monkeypatch.setattr(settings, "metrics_token", "s3cret-scrape")
    assert c.get("/metrics").status_code == 401
    assert c.get("/metrics", headers={"Authorization": "Bearer nope"}).status_code == 401
    obs.metrics.reset()
    c.get("/api/v1/health")
    obs.metrics.job_state("failed")
    body = c.get("/metrics", headers={"Authorization": "Bearer s3cret-scrape"}).text
    assert 'archmind_http_requests_total{method="GET",route="/api/v1/health",status="200"} 1' in body
    assert "archmind_http_request_seconds_count" in body
    assert 'archmind_jobs_total{state="failed"} 1' in body
