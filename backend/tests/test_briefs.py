from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from fixture_identity import TEST_OWNER

from app import main
from app.analysis_schemas import ProjectAnalysis
from app.blueprint_schemas import BlueprintPlan
from app.brief_schemas import BRIEF_STORAGE_PREFIX
from app.database import get_db
from app.models.project import ClientResponse, Project
from app.routes import blueprints, clarifications, projects


ORIGINAL = " \tArchive pilot — नमस्ते\r\nBudget: ₹50,000\r\nDeadline: 2027-06-01\n  "
INVALID_REVISION = "0" * 64


@pytest.fixture
def harness(tmp_path, monkeypatch, test_identity):
    engine = create_engine(f"sqlite:///{(tmp_path / 'briefs.sqlite').as_posix()}")
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(main, "engine", engine)

    def override_db():
        with factory() as db:
            yield db

    monkeypatch.setitem(main.app.dependency_overrides, get_db, override_db)

    def fail_ai(*args, **kwargs):
        pytest.fail("Unexpected AI invocation")

    monkeypatch.setattr(projects, "analyze_request", fail_ai)
    monkeypatch.setattr(clarifications, "reanalyze", fail_ai)
    monkeypatch.setattr(blueprints, "generate_blueprint", fail_ai)
    try:
        with TestClient(main.app) as client:
            yield client, factory
    finally:
        engine.dispose()


def requirement(id_, name, category, evidence=None, *, status="confirmed", applicability="required"):
    return {
        "id": id_, "name": name, "category": category, "description": name,
        "status": status, "applicability": applicability, "source": "client_request",
        "importance": "high", "evidence": [evidence] if evidence else [],
        "clarification_question": f"Please specify {name}." if status != "confirmed" else None,
    }


def analysis(requirements=None):
    return ProjectAnalysis.model_validate({
        "project_type": "hybrid research and publishing",
        "domain": "archive operations",
        "summary": "Create an archive pilot.",
        "requirements": requirements or [
            requirement("R1", "Archive pilot", "Deliverables", "Archive pilot"),
        ],
        "domain_uncertainties": [],
        "deliverables": ["Archive pilot", "Candidate indexing approach"],
    })


def seed(factory, *, stored_analysis=True, original=ORIGINAL, legacy=None):
    data = analysis() if stored_analysis is True else stored_analysis
    with factory() as db:
        project = Project(
            owner_id=TEST_OWNER,
            title="Archive pilot", original_request=original,
            analysis=data.model_dump(mode="json") if data else None, brief=legacy,
        )
        db.add(project)
        db.commit()
        return f"/api/projects/{project.id}"


def get_brief(client, url):
    response = client.get(url + "/brief")
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "no-store"
    return response.json()


def revisions(current):
    return {
        "expected_source_revision": current["current_source_revision"],
        "expected_edit_revision": current["edit_revision"],
    }


def generate(client, url, current=None, *, acknowledge=False):
    current = current if current is not None else get_brief(client, url)
    return client.post(url + "/brief", json={
        **revisions(current), "acknowledge_regeneration": acknowledge,
    })


def save(client, url, current, narrative):
    return client.patch(url + "/brief", json={**revisions(current), "narrative": narrative})


def assert_conflict(response, code):
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == code


def confirm(client, url):
    before = client.get(url + "/confirmation").json()
    result = client.post(url + "/confirmation", json={
        "revision": before["revision"], "confirmed": True,
    })
    assert result.status_code == 200, result.text
    return result.json()["revision"]


def test_missing_project_and_analysis(harness):
    client, factory = harness
    for method in ("GET", "POST", "PATCH"):
        inputs = {} if method == "GET" else {"json": {
            "expected_source_revision": INVALID_REVISION,
            "expected_edit_revision": INVALID_REVISION,
            **({"narrative": {"overview_notes": "Note"}} if method == "PATCH" else {}),
        }}
        assert client.request(method, "/api/projects/unknown/brief", **inputs).status_code == 404

    url = seed(factory, stored_analysis=None)
    current = get_brief(client, url)
    assert current["status"] == "not_generated"
    assert current["current_source_revision"] is None
    assert_conflict(client.post(url + "/brief", json={
        "expected_source_revision": INVALID_REVISION, "expected_edit_revision": None,
    }), "missing_analysis")


def test_draft_preserves_classifications_evidence_and_provenance(harness):
    client, factory = harness
    data = analysis([
        requirement("R1", "Archive pilot", "Deliverables", "Archive pilot"),
        requirement("R2", "Budget", "Budget", "Budget: ₹50,000"),
        requirement("R3", "Deadline", "Timeline", "Deadline: 2027-06-01"),
        requirement("R4", "Access", "Security", status="missing"),
        requirement("R5", "Hosting", "Infrastructure", "Archive pilot", status="unclear"),
        requirement("R6", "Export", "Interoperability", "Archive pilot", status="conflicting"),
        requirement("R7", "Packaging", "Custom domain", "Archive pilot", applicability="not_applicable"),
        requirement("R8", "Objective", "Project objective", "Archive pilot"),
        requirement("R9", "Constraint", "Technical constraints", "Archive pilot"),
        requirement("R10", "Definition of done", "Definition of done", "Archive pilot"),
        requirement("R11", "Acceptance criteria", "Acceptance criteria", "Archive pilot"),
    ])
    url = seed(factory, stored_analysis=data)
    response = generate(client, url)
    assert response.status_code == 200, response.text
    doc = response.json()
    assert doc["status"] == doc["brief"]["generated_as"] == "draft"
    snapshot = doc["brief"]["snapshot"]
    assert snapshot["original_request"] == ORIGINAL
    assert snapshot["readiness"]["status"] == "needs_clarification"
    assert snapshot["confirmed_scope"] is snapshot["blueprint_summary"] is None
    groups = snapshot["requirements"]
    assert [r["id"] for r in groups["missing"]] == ["R4"]
    assert [r["id"] for r in groups["unclear"]] == ["R5"]
    assert [r["id"] for r in groups["conflicting"]] == ["R6"]
    assert next(r for r in groups["confirmed"] if r["id"] == "R7")["applicability"] == "not_applicable"
    assert {q["requirement_ids"][0] for q in snapshot["outstanding_questions"]} == {"R4", "R5", "R6"}
    assert snapshot["budget"][0]["evidence"] == ["Budget: ₹50,000"]
    assert snapshot["timeline"][0]["text"] == "Deadline: 2027-06-01"
    for section in ("objectives", "constraints", "definition_of_done", "acceptance_criteria"):
        assert snapshot[section][0]["provenance"] == "client_evidence"
    assert snapshot["deliverables"][0]["requirement_ids"] == ["R1"]
    assert snapshot["deliverables"][1]["provenance"] == "analysis_candidate"
    assert get_brief(client, url) == doc
    assert client.get(url).json()["brief"] is None
    assert client.get("/api/projects").json()[0]["brief"] is None


def test_ambiguous_budget_and_timeline_are_not_reported_as_confirmed(harness):
    client, factory = harness
    url = seed(factory, original="Maybe budget is ₹25,000. Deadline: 2027-15-99", stored_analysis=analysis([
        requirement("R1", "Budget", "Budget", "budget is ₹25,000"),
        requirement("R2", "Deadline", "Deadline", "Deadline: 2027-15-99"),
    ]))
    snapshot = generate(client, url).json()["brief"]["snapshot"]
    assert snapshot["budget"] == snapshot["timeline"] == []
    assert len(snapshot["requirements"]["confirmed"]) == 2


@pytest.mark.parametrize("state", ["saved", "processing", "failed", "future_state"])
def test_unprocessed_responses_invalidate_and_label_last_analysis(harness, state):
    client, factory = harness
    data = analysis([requirement("R1", "Budget", "Budget", "Budget: ₹50,000")])
    url = seed(factory, stored_analysis=data)
    confirm(client, url)
    before = generate(client, url).json()
    assert before["status"] == "finalized"
    assert before["brief"]["snapshot"]["budget"][0]["text"] == "Budget: ₹50,000"
    with factory.begin() as db:
        db.add(ClientResponse(project_id=before["project_id"], round_number=1, answers={
            "processing_state": state,
            "idempotency_key": "private-submission-metadata",
            "request_hash": "private-request-metadata",
            "answers": [{
                "question_id": "Q-budget", "requirement_ids": ["R1"],
                "question_snapshot": {"text": "What is the confirmed budget?"},
                "value": "Budget: ₹999",
            }],
        }))
    stale = get_brief(client, url)
    assert stale["status"] == "stale"
    assert stale["edit_revision"] == before["edit_revision"]
    assert_conflict(save(client, url, stale, {"objective_notes": "Racing edit"}), "source_revision_conflict")
    response = generate(client, url, stale, acknowledge=True)
    assert response.status_code == 200, response.text
    assert "private-submission-metadata" not in response.text
    assert "private-request-metadata" not in response.text
    result = response.json()
    assert result["status"] == "draft"
    snapshot = result["brief"]["snapshot"]
    assert snapshot["readiness"]["score"] == 100
    assert snapshot["readiness"]["status"] == "analysis_outdated"
    assert snapshot["readiness"]["analysis_current"] is False
    assert snapshot["confirmed_scope"] is None
    assert snapshot["budget"] == []
    assert snapshot["requirements"]["confirmed"] == []
    pending, = snapshot["requirements"]["pending_review"]
    assert pending["id"] == "R1"
    assert pending["status"] == "confirmed"
    record, = snapshot["clarification_responses"]
    assert record["processing_state"] == (state if state != "future_state" else "unknown")
    assert record["pending_analysis"] is True
    assert record["answers"][0]["value"] == "Budget: ₹999"


def test_edit_and_regeneration_are_revision_safe_and_no_op_when_unchanged(harness):
    client, factory = harness
    url = seed(factory)
    initial = get_brief(client, url)
    draft = generate(client, url, initial).json()
    assert draft["status"] == "draft"
    assert draft["brief"]["snapshot"]["readiness"]["score"] == 100
    assert_conflict(generate(client, url, initial), "edit_revision_conflict")
    assert_conflict(generate(client, url, draft), "acknowledgement_required")
    key = draft["project_id"]
    updated = save(client, url, draft, {"overview_notes": "Editorial note"}).json()
    assert updated["edit_revision"] != draft["edit_revision"]
    assert updated["current_source_revision"] == draft["current_source_revision"]
    assert updated["brief"]["snapshot"] == draft["brief"]["snapshot"]
    assert updated["brief"]["narrative"]["provenance"] == "user_authored"
    assert_conflict(save(client, url, draft, {"overview_notes": "Old tab"}), "edit_revision_conflict")
    with factory() as db:
        project = db.get(Project, key)
        before = project.brief, project.updated_at
    assert save(client, url, updated, {"overview_notes": "Editorial note"}).json() == updated
    assert generate(client, url, updated, acknowledge=True).json() == updated
    with factory() as db:
        project = db.get(Project, key)
        assert (project.brief, project.updated_at) == before

    confirm(client, url)
    stale = get_brief(client, url)
    assert stale["status"] == "stale"
    assert_conflict(generate(client, url, updated, acknowledge=True), "source_revision_conflict")
    result = generate(client, url, stale, acknowledge=True).json()
    assert result["status"] == "finalized"
    assert result["brief"]["narrative"]["overview_notes"] == "Editorial note"
    cleared = save(client, url, result, {"overview_notes": None}).json()
    assert cleared["brief"]["narrative"]["overview_notes"] is None
    assert cleared["status"] == "finalized"
    assert [item["id"] for item in cleared["brief"]["snapshot"]["confirmed_scope"]] == ["R1"]


@pytest.mark.parametrize("payload", [
    {"readiness": 100},
    {"narrative": {"source_revision": INVALID_REVISION}},
    {"narrative": {"overview_notes": "a" * 4001}},
    {"narrative": {"overview_notes": 123}},
    {"narrative": {}},
])
def test_rejects_invalid_or_authoritative_edits(harness, payload):
    client, factory = harness
    url = seed(factory)
    draft = generate(client, url).json()
    response = client.patch(url + "/brief", json={
        **revisions(draft), **payload,
    })
    assert response.status_code == 422
    assert get_brief(client, url) == draft


def test_requires_revision_and_boolean_acknowledgement(harness):
    client, factory = harness
    url = seed(factory)
    current = get_brief(client, url)
    for invalid in (
        {"expected_source_revision": "bad"},
        {"acknowledge_regeneration": "true"},
        {"status": "finalized"},
    ):
        response = client.post(url + "/brief", json={**revisions(current), **invalid})
        assert response.status_code == 422
    assert get_brief(client, url) == current


def test_legacy_conversion_archives_exact_text(harness):
    client, factory = harness
    legacy = "   Earlier brief\n<b>client text</b> — ₹  \r\n"
    url = seed(factory, legacy=legacy)
    current = get_brief(client, url)
    assert current["status"] == "legacy"
    assert current["legacy_text"] == client.get(url).json()["brief"] == legacy
    assert_conflict(generate(client, url, current), "acknowledgement_required")
    converted = generate(client, url, current, acknowledge=True).json()
    assert converted["status"] == "draft"
    assert converted["edit_revision"] != current["edit_revision"]
    assert get_brief(client, url)["legacy_text"] == legacy
    assert client.get(url).json()["brief"] is None


@pytest.mark.parametrize("raw", [
    BRIEF_STORAGE_PREFIX + '{"storage_version": 1, "document": "private raw text"',
    BRIEF_STORAGE_PREFIX + '{"storage_version": 2, "document": "private raw text"}',
    BRIEF_STORAGE_PREFIX + '{"storage_version": 1, "document": "private raw text"}',
    "  " + BRIEF_STORAGE_PREFIX + "private raw text",
])
def test_corrupt_or_unsupported_storage_is_never_exposed_or_overwritten(harness, raw):
    client, factory = harness
    url = seed(factory, legacy=raw)
    revision = INVALID_REVISION
    for method, args in (
        ("GET", {}),
        ("POST", {"json": {
            "expected_source_revision": revision, "expected_edit_revision": None,
            "acknowledge_regeneration": True,
        }}),
        ("PATCH", {"json": {
            "expected_source_revision": revision, "expected_edit_revision": revision,
            "narrative": {"overview_notes": "Overwrite"},
        }}),
    ):
        response = client.request(method, url + "/brief", **args)
        assert response.status_code == 500
        assert response.json()["detail"]["code"] == "invalid_brief_storage"
        assert "private raw text" not in response.text
    assert client.get(url).json()["brief"] is None
    with factory() as db:
        assert db.get(Project, url.split("/")[-1]).brief == raw


def test_simultaneous_updates_use_independent_sessions(harness):
    client, factory = harness
    url = seed(factory)
    draft = generate(client, url).json()
    start = Barrier(2, timeout=5)

    def update(text):
        start.wait()
        return save(client, url, draft, {"overview_notes": text})

    with ThreadPoolExecutor(max_workers=2) as workers:
        responses = list(workers.map(update, ("First writer", "Second writer")))
    assert sorted(response.status_code for response in responses) == [200, 409]
    winner = next(response.json() for response in responses if response.status_code == 200)
    assert_conflict(next(response for response in responses if response.status_code == 409),
                    "edit_revision_conflict")
    assert get_brief(client, url) == winner
    with TestClient(main.app) as reopened:
        assert get_brief(reopened, url) == winner


def test_source_revision_ignores_json_key_order_and_tracks_analysis(harness):
    client, factory = harness
    url = seed(factory)
    draft = generate(client, url).json()
    with factory.begin() as db:
        project = db.get(Project, draft["project_id"])
        project.analysis = dict(reversed(list(project.analysis.items())))
        project.updated_at = datetime(2040, 1, 1, tzinfo=timezone.utc)
    assert get_brief(client, url) == draft

    with factory.begin() as db:
        project = db.get(Project, draft["project_id"])
        project.analysis = {**project.analysis, "summary": "Updated archive analysis"}
    stale = get_brief(client, url)
    assert stale["status"] == "stale"
    assert stale["current_source_revision"] != draft["current_source_revision"]
    assert stale["edit_revision"] == draft["edit_revision"]
    assert "Updated archive analysis" not in stale["brief"]["snapshot"]["analysis_overview"]
    assert_conflict(save(client, url, draft, {"objective_notes": "Old draft"}), "source_revision_conflict")


def test_mocked_clarification_confirmation_and_valid_blueprint_flow(harness, monkeypatch):
    client, factory = harness
    initial = analysis([
        requirement("R1", "Archive pilot", "Deliverables", "Archive pilot"),
        requirement("R2", "Budget", "Budget", status="missing"),
    ])
    updated = analysis([
        requirement("R1", "Archive pilot", "Deliverables", "Archive pilot"),
        requirement("R2", "Budget", "Budget", "Budget: ₹50,000"),
    ])
    monkeypatch.setattr(projects, "analyze_request", lambda request: initial)
    monkeypatch.setattr(clarifications, "reanalyze", lambda *_: updated)

    def mock_blueprint(project_type, domain, scope):
        # The normal Blueprint route commits its reservation before calling AI.
        # A brief GET during that window must retain the same source revision.
        assert get_brief(client, url) == finalized
        ids = [item.id for item in scope]
        return BlueprintPlan.model_validate({
            "objective": "Deliver the archive", "implementation_strategy": "Build and verify the archive",
            "tasks": [{"id": "T1", "title": "Build", "action": "Implement the archive",
                       "requirement_ids": ids, "depends_on": [], "acceptance_checks": ["Archive opens"]}],
            "milestones": [{"title": "Handover", "objective": "Review archive", "task_ids": ["T1"]}],
            "deliverables": [{"title": "Archive", "description": "Packaged archive",
                              "requirement_ids": ids, "acceptance_criteria": ["Archive opens"]}],
            "risks": [], "recommendations": ["Consider a dry run"],
        })

    monkeypatch.setattr(blueprints, "generate_blueprint", mock_blueprint)
    created = client.post("/api/projects", json={"title": "Archive pilot", "original_request": "Archive pilot"})
    url = f"/api/projects/{created.json()['id']}"
    assert client.post(url + "/analyze").status_code == 200
    assert client.get(url + "/radar").json()["counts"]["missing"] == 1
    assert generate(client, url).json()["status"] == "draft"
    form = client.get(url + "/clarifications").json()
    submitted = client.post(url + "/responses", json={
        "idempotency_key": "archive-client-round-one", "form_revision": form["revision"],
        "answers": [{"question_id": form["questions"][0]["id"], "value": "Budget: ₹50,000"}],
    })
    assert submitted.status_code == 202, submitted.text
    assert submitted.json()["processing_state"] == "analyzed"
    assert client.get(url + "/readiness").json()["score"] == 100
    assert get_brief(client, url)["status"] == "stale"
    revision = confirm(client, url)
    finalized = generate(client, url, acknowledge=True).json()
    assert finalized["status"] == "finalized"
    assert finalized["brief"]["snapshot"]["budget"][0]["text"] == "Budget: ₹50,000"
    assert finalized["brief"]["snapshot"]["blueprint_summary"] is None
    result = client.post(url + "/blueprint", json={"revision": revision})
    assert result.status_code == 200, result.text
    assert get_brief(client, url)["status"] == "stale"
    brief = generate(client, url, acknowledge=True).json()
    snapshot = brief["brief"]["snapshot"]
    assert snapshot["blueprint_summary"]["revision"] == revision
    assert snapshot["acceptance_criteria"][0]["provenance"] == "blueprint_plan"
    assert snapshot["acceptance_criteria"][0]["requirement_ids"] == ["R1", "R2"]
    assert snapshot["clarification_responses"][0]["processing_state"] == "analyzed"
    assert client.get(url + "/responses").json()["responses"][0]["round_number"] == 1
    assert client.get("/api/projects").json()[0]["original_request"] == "Archive pilot"

    # A stale stored plan is unavailable even when the current scope is confirmed.
    with factory.begin() as db:
        project = db.get(Project, created.json()["id"])
        storage = project.blueprint
        project.blueprint = {
            **storage,
            "blueprint": {**storage["blueprint"], "revision": INVALID_REVISION},
            "generation": {"revision": revision, "started_at": datetime.now(timezone.utc).isoformat()},
        }
    assert get_brief(client, url)["status"] == "stale"
    regenerated = generate(client, url, acknowledge=True).json()
    assert regenerated["status"] == "finalized"
    assert regenerated["brief"]["snapshot"]["blueprint_summary"] is None
