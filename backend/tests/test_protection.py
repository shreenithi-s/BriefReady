import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
from threading import Event

import pytest
from uvicorn.logging import AccessFormatter

from app import protection
from app.clarification_schemas import AnswerInput, ResponseSubmission
from app.models.project import ClientResponse
from app.routes import clarifications, projects
from app.services.gemini_service import AnalysisError
from test_auth import api, authorization, jwks, token
from test_briefs import analysis


def configure(monkeypatch, **settings):
    for key, value in settings.items():
        monkeypatch.setenv(f"BRIEFREADY_{key}", str(value))
    protection.limits.cache_clear()
    protection.ai_protection.cache_clear()


def owner(key, subject):
    return authorization(token(key, sub=subject))


def create(client, headers):
    response = client.post("/api/projects", headers=headers, json={
        "title": "Archive planning", "original_request": "Build a private searchable archive.",
    })
    assert response.status_code == 201
    return f"/api/projects/{response.json()['id']}"


def assert_throttled(response, seconds):
    assert response.status_code == 429
    assert response.headers["Retry-After"] == str(seconds)
    assert response.json()["detail"]["code"] == "rate_limited"


def test_user_budget_recovers_and_cached_results_do_not_charge(api, monkeypatch):
    client, _, key = api
    configure(monkeypatch, AI_USER_PER_MINUTE=1)
    now = 100
    monkeypatch.setattr(protection, "monotonic", lambda: now)
    calls = []
    monkeypatch.setattr(projects, "analyze_request", lambda request: calls.append(request) or analysis())
    alice, bob = owner(key, "alice"), owner(key, "bob")
    first, second, other = create(client, alice), create(client, alice), create(client, bob)
    assert client.post(first + "/analyze", headers=bob).status_code == 404
    assert client.post(first + "/analyze", headers=alice).status_code == 200
    assert client.post(first + "/analyze", headers=alice).status_code == 200
    assert_throttled(client.post(second + "/analyze", headers=alice), 60)
    assert client.get(second, headers=alice).json()["analysis"] is None
    assert client.post(other + "/analyze", headers=bob).status_code == 200
    assert len(calls) == 2
    now += 60
    assert client.post(second + "/analyze", headers=alice).status_code == 200
    assert len(calls) == 3


def test_global_call_budgets_apply_across_owners_and_recover(api, monkeypatch):
    client, _, key = api
    configure(monkeypatch, AI_CALLS_PER_MINUTE=4, AI_CALLS_PER_DAY=8)
    now = 100
    monkeypatch.setattr(protection, "monotonic", lambda: now)
    alice, bob = owner(key, "alice"), owner(key, "bob")
    first, second, third = create(client, alice), create(client, bob), create(client, bob)
    monkeypatch.setattr(projects, "analyze_request", lambda _: analysis())
    assert client.post(first + "/analyze", headers=alice).status_code == 200
    assert_throttled(client.post(second + "/analyze", headers=bob), 60)
    now += 60
    assert client.post(second + "/analyze", headers=bob).status_code == 200
    assert_throttled(client.post(third + "/analyze", headers=bob), 86340)
    now += 86340
    assert client.post(third + "/analyze", headers=bob).status_code == 200


def test_concurrency_and_project_conflict_release_on_provider_failure(api, monkeypatch):
    client, _, key = api
    configure(monkeypatch, AI_CONCURRENCY=1)
    alice, bob = owner(key, "alice"), owner(key, "bob")
    first, second = create(client, alice), create(client, bob)
    started, release = Event(), Event()

    def blocked(_):
        started.set()
        assert release.wait(timeout=10)
        raise AnalysisError("simulated failure")

    monkeypatch.setattr(projects, "analyze_request", blocked)
    with ThreadPoolExecutor(max_workers=1) as executor:
        request = executor.submit(client.post, first + "/analyze", headers=alice)
        try:
            assert started.wait(timeout=5)
            pending = client.post(first + "/analyze", headers=alice)
            assert pending.status_code == 409
            assert pending.json()["detail"]["code"] == "ai_in_progress"
            assert_throttled(client.post(second + "/analyze", headers=bob), 1)
        finally:
            release.set()
        assert request.result(timeout=5).status_code == 503
    monkeypatch.setattr(projects, "analyze_request", lambda _: analysis())
    assert client.post(second + "/analyze", headers=bob).status_code == 200


def test_reanalysis_rejects_an_inflight_duplicate_and_reuses_the_finished_result(api, monkeypatch):
    client, factory, key = api
    headers = owner(key, "alice")
    url = create(client, headers)
    monkeypatch.setattr(projects, "analyze_request", lambda _: analysis())
    assert client.post(url + "/analyze", headers=headers).status_code == 200
    with factory.begin() as db:
        db.add(ClientResponse(project_id=url.rsplit("/", 1)[1], round_number=1, answers={
            "processing_state": "failed", "answers": [{"question_id": "scope", "value": "CSV"}],
        }))
    started, release = Event(), Event()
    calls = []

    def reanalyze(_, previous, history):
        calls.append(history)
        started.set()
        assert release.wait(timeout=10)
        return previous

    monkeypatch.setattr(clarifications, "reanalyze", reanalyze)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(client.post, url + "/reanalyze", headers=headers)
        try:
            assert started.wait(timeout=5)
            assert client.post(url + "/reanalyze", headers=headers).status_code == 409
        finally:
            release.set()
        assert pending.result(timeout=5).status_code == 202
    assert client.post(url + "/reanalyze", headers=headers).json()["processing_state"] == "analyzed"
    assert len(calls) == 1


def test_limits_prevent_writes_and_do_not_echo_client_data(api, monkeypatch):
    client, _, key = api
    configure(monkeypatch, PROJECT_BODY_BYTES=256, REQUEST_CHARS=24)
    headers = owner(key, "alice")
    response = client.post("/api/projects", headers=headers, json={"title": "Allowed", "original_request": "X" * 300})
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "request_too_large"
    marker = "private marker in invalid project text"
    response = client.post("/api/projects", headers=headers, json={"title": "Allowed", "original_request": marker})
    assert response.status_code == 422
    assert marker not in response.text
    assert client.get("/api/projects", headers=headers).json() == []


def test_streamed_body_is_rejected_without_content_length(monkeypatch):
    configure(monkeypatch, PROJECT_BODY_BYTES=4)
    events = iter([
        {"type": "http.request", "body": b"12", "more_body": True},
        {"type": "http.request", "body": b"345", "more_body": False},
    ])
    sent = []

    async def route(*args):
        pytest.fail("Oversized content reached the route")

    async def receive():
        return next(events)

    async def send(message):
        sent.append(message)

    asyncio.run(protection.ProjectBodyLimit(route)(
        {"type": "http", "method": "POST", "path": "/api/projects", "headers": []}, receive, send,
    ))
    assert sent[0]["status"] == 413


def test_clarification_input_limits_are_configurable(monkeypatch):
    configure(monkeypatch, ANSWER_CHARS=5, ANSWER_COUNT=1, CHOICE_COUNT=2)
    assert AnswerInput(question_id="scope", value=["alpha", "beta"]).value == ["alpha", "beta"]
    for value in ("too long", ["a", "b", "c"], {"unexpected": "shape"}, float("inf")):
        with pytest.raises(ValueError):
            AnswerInput(question_id="scope", value=value)
    with pytest.raises(ValueError):
        ResponseSubmission(idempotency_key="answer-key", form_revision="revision",
                           answers=[{"question_id": "one", "value": True}, {"question_id": "two", "value": True}])


def test_access_logs_keep_only_method_and_status():
    log = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "%s %s %s %s %d",
                            ("private-address", "POST", "/private?value=client-content", "1.1", 429), None)
    assert protection.safe_access_log.filter(log)
    formatter = AccessFormatter("%(request_line)s %(status_code)s", use_colors=False)
    assert formatter.format(log) == "POST [redacted] HTTP/1.1 429 Too Many Requests"
