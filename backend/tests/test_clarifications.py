import pytest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.analysis_schemas import ProjectAnalysis
from app.database import Base, get_db
from app.main import app
from app.models.project import Project


@pytest.fixture
def api(test_identity):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def analysis():
    return ProjectAnalysis.model_validate({
        "project_type": "Hybrid research platform", "domain": "Marine archaeology",
        "summary": "Research platform", "domain_uncertainties": ["Data custody model"],
        "deliverables": ["Platform"], "requirements": [
            {"id": "R-1", "category": "Data stewardship", "name": "Data custody",
             "description": "Determine who controls research data", "status": "missing",
             "applicability": "undetermined", "source": "ai_discovery", "importance": "high",
             "evidence": [], "clarification_question": "Who controls the research data?"},
            {"id": "R-2", "category": "Technical", "name": "Export format",
             "description": "Determine archive format", "status": "missing",
             "applicability": "required", "source": "ai_discovery", "importance": "medium",
             "evidence": [], "clarification_question": "What archive format is needed?"},
        ]})


def create_analyzed(api, monkeypatch):
    from app.routes import projects
    monkeypatch.setattr(projects, "analyze_request", lambda request: analysis())
    created = api.post("/api/projects", json={"title": "Research", "original_request": "Build a marine research platform"}).json()
    assert api.post(f"/api/projects/{created['id']}/analyze").status_code == 200
    return created["id"]


def test_get_form_is_deterministic_and_does_not_call_ai(api, monkeypatch):
    project_id = create_analyzed(api, monkeypatch)
    from app.routes import clarifications
    monkeypatch.setattr(clarifications, "reanalyze", lambda *args: pytest.fail("GET called AI"))
    first = api.get(f"/api/projects/{project_id}/clarifications").json()
    second = api.get(f"/api/projects/{project_id}/clarifications").json()
    assert first == second
    assert {q["input_type"] for q in first["questions"]} == {"text"}
    assert all(q["blocking"] and q["requirement_ids"] for q in first["questions"])


def test_invalid_and_empty_submission_do_not_call_ai(api, monkeypatch):
    project_id = create_analyzed(api, monkeypatch)
    form = api.get(f"/api/projects/{project_id}/clarifications").json()
    from app.routes import clarifications
    monkeypatch.setattr(clarifications, "reanalyze", lambda *args: pytest.fail("Invalid submission called AI"))
    base = {"form_revision": form["revision"], "idempotency_key": "submission-0001"}
    assert api.post(f"/api/projects/{project_id}/responses", json={**base, "answers": []}).status_code == 422
    invalid = {**base, "idempotency_key": "submission-0002", "answers": [{"question_id": "bogus", "value": "x"}]}
    assert api.post(f"/api/projects/{project_id}/responses", json=invalid).status_code == 422
    assert api.get(f"/api/projects/{project_id}/responses").json()["responses"] == []


def test_saved_response_survives_ai_failure_and_retry(api, monkeypatch):
    project_id = create_analyzed(api, monkeypatch)
    form = api.get(f"/api/projects/{project_id}/clarifications").json()
    q = form["questions"][0]
    from app.routes import clarifications
    monkeypatch.setattr(clarifications, "reanalyze", lambda *args: (_ for _ in ()).throw(RuntimeError("temporary")))
    payload = {"form_revision": form["revision"], "idempotency_key": "submission-failure-01",
               "answers": [{"question_id": q["id"], "value": "The institution holds the data."}]}
    first = api.post(f"/api/projects/{project_id}/responses", json=payload)
    assert first.status_code == 202
    assert first.json()["processing_state"] == "failed"
    history = api.get(f"/api/projects/{project_id}/responses").json()["responses"]
    assert len(history) == 1
    assert history[0]["answers"]["answers"][0]["value"] == "The institution holds the data."
    duplicate = api.post(f"/api/projects/{project_id}/responses", json=payload)
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["processing_state"] == "failed"
    assert duplicate.json()["analysis_updated"] is False
    monkeypatch.setattr(clarifications, "reanalyze", lambda original, previous, history: previous)
    retried = api.post(f"/api/projects/{project_id}/reanalyze")
    assert retried.status_code == 202
    assert retried.json()["processing_state"] == "analyzed"
    assert len(api.get(f"/api/projects/{project_id}/responses").json()["responses"]) == 1


def test_stale_form_submission_rejected(api, monkeypatch):
    project_id = create_analyzed(api, monkeypatch)
    form = api.get(f"/api/projects/{project_id}/clarifications").json()
    from app.routes import clarifications
    calls = []
    monkeypatch.setattr(clarifications, "reanalyze", lambda *args: calls.append(args))
    payload = {"form_revision": "stale", "idempotency_key": "submission-stale-01",
               "answers": [{"question_id": form["questions"][0]["id"], "value": "answer"}]}
    assert api.post(f"/api/projects/{project_id}/responses", json=payload).status_code == 409
    assert calls == []
    assert api.get(f"/api/projects/{project_id}/responses").json()["responses"] == []


def test_duplicate_after_success_does_not_call_ai_or_modify_analysis(api, monkeypatch):
    project_id = create_analyzed(api, monkeypatch)
    from app.routes import clarifications
    calls = []

    def fake_reanalyze(original, previous, history):
        calls.append(1)
        return previous.model_copy(update={"summary": "Updated from submitted answer."})

    monkeypatch.setattr(clarifications, "reanalyze", fake_reanalyze)
    form = api.get(f"/api/projects/{project_id}/clarifications").json()
    payload = {"form_revision": form["revision"], "idempotency_key": "successful-duplicate-01",
               "answers": [{"question_id": form["questions"][0]["id"], "value": "A valid answer."}]}
    original = api.post(f"/api/projects/{project_id}/responses", json=payload).json()
    before_duplicate = api.get(f"/api/projects/{project_id}").json()["analysis"]
    duplicate = api.post(f"/api/projects/{project_id}/responses", json=payload).json()
    after_duplicate = api.get(f"/api/projects/{project_id}").json()["analysis"]
    history = api.get(f"/api/projects/{project_id}/responses").json()["responses"]

    assert original["processing_state"] == "analyzed"
    assert duplicate["response_id"] == original["response_id"]
    assert duplicate["processing_state"] == "analyzed"
    assert duplicate["duplicate"] is True
    assert duplicate["analysis_updated"] is False
    assert calls == [1]
    assert after_duplicate == before_duplicate
    assert len(history) == 1


def test_idempotency_key_cannot_be_reused_for_different_answers(api, monkeypatch):
    project_id = create_analyzed(api, monkeypatch)
    form = api.get(f"/api/projects/{project_id}/clarifications").json()
    from app.routes import clarifications
    monkeypatch.setattr(clarifications, "reanalyze", lambda *args: (_ for _ in ()).throw(RuntimeError("offline")))
    key = "same-key-request-001"
    first = {"form_revision": form["revision"], "idempotency_key": key,
             "answers": [{"question_id": form["questions"][0]["id"], "value": "First answer."}]}
    assert api.post(f"/api/projects/{project_id}/responses", json=first).status_code == 202
    changed = {**first, "answers": [{"question_id": form["questions"][0]["id"], "value": "Different answer."}]}
    assert api.post(f"/api/projects/{project_id}/responses", json=changed).status_code == 409
    assert len(api.get(f"/api/projects/{project_id}/responses").json()["responses"]) == 1


def test_overlapping_submissions_are_idempotent_and_stale_safe(tmp_path, monkeypatch, test_identity):
    db_path = tmp_path / "overlap.sqlite"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    entered = Event()
    release = Event()
    try:
        with TestClient(app) as client:
            from app.routes import projects, clarifications
            monkeypatch.setattr(projects, "analyze_request", lambda request: analysis())
            created = client.post("/api/projects", json={
                "title": "Concurrent research", "original_request": "Build a marine research platform"}).json()
            project_id = created["id"]
            assert client.post(f"/api/projects/{project_id}/analyze").status_code == 200
            form = client.get(f"/api/projects/{project_id}/clarifications").json()
            qid = form["questions"][0]["id"]

            def delayed_reanalysis(original, previous, history):
                entered.set()
                assert release.wait(timeout=5)
                return previous

            monkeypatch.setattr(clarifications, "reanalyze", delayed_reanalysis)
            first_payload = {"form_revision": form["revision"], "idempotency_key": "overlap-key-0001",
                             "answers": [{"question_id": qid, "value": "First accepted answer."}]}
            with ThreadPoolExecutor(max_workers=1) as pool:
                first_future = pool.submit(client.post, f"/api/projects/{project_id}/responses", json=first_payload)
                assert entered.wait(timeout=5)
                duplicate = client.post(f"/api/projects/{project_id}/responses", json=first_payload)
                assert duplicate.status_code == 202
                assert duplicate.json()["duplicate"] is True
                assert duplicate.json()["analysis_updated"] is False
                stale = client.post(f"/api/projects/{project_id}/responses", json={
                    **first_payload, "idempotency_key": "overlap-key-0002"})
                assert stale.status_code == 409
                with factory() as concurrent_db:
                    project = concurrent_db.get(Project, project_id)
                    newer_analysis = dict(project.analysis)
                    newer_analysis["summary"] = "A newer valid concurrent update."
                    project.analysis = newer_analysis
                    concurrent_db.commit()
                release.set()
                first_result = first_future.result(timeout=5)
                assert first_result.status_code == 202
                assert first_result.json()["analysis_updated"] is False
                saved_project = client.get(f"/api/projects/{project_id}").json()
                assert saved_project["analysis"]["summary"] == "A newer valid concurrent update."
            assert len(client.get(f"/api/projects/{project_id}/responses").json()["responses"]) == 1
    finally:
        release.set()
        app.dependency_overrides.clear()
        engine.dispose()


def test_semantic_grouping_keeps_all_requirement_links():
    from app.services.clarification_service import build_clarification_form
    value = analysis()
    value.clarification_groups = [["R-1", "R-2"]]
    form = build_clarification_form("P1", value)
    assert len(form.questions) == 1
    assert set(form.questions[0].requirement_ids) == {"R-1", "R-2"}
    assert len(value.requirements) == 2


def test_unresolved_answers_without_correction_become_conflicting(api, monkeypatch):
    project_id = create_analyzed(api, monkeypatch)
    from app.routes import clarifications
    monkeypatch.setattr(clarifications, "reanalyze", lambda original, previous, history: previous)
    first_form = api.get(f"/api/projects/{project_id}/clarifications").json()
    qid = first_form["questions"][0]["id"]
    first_payload = {"form_revision": first_form["revision"], "idempotency_key": "conflict-answer-001",
                     "answers": [{"question_id": qid, "value": "The institution owns it."}]}
    assert api.post(f"/api/projects/{project_id}/responses", json=first_payload).json()["processing_state"] == "analyzed"
    second_form = api.get(f"/api/projects/{project_id}/clarifications").json()
    second_payload = {"form_revision": second_form["revision"], "idempotency_key": "conflict-answer-002",
                      "answers": [{"question_id": qid, "value": "The project team owns it."}]}
    assert api.post(f"/api/projects/{project_id}/responses", json=second_payload).json()["processing_state"] == "analyzed"
    project = api.get(f"/api/projects/{project_id}").json()
    assert next(item for item in project["analysis"]["requirements"] if item["id"] == "R-1")["status"] == "conflicting"
    assert len(api.get(f"/api/projects/{project_id}/responses").json()["responses"]) == 2


def test_explicit_correction_is_preserved_as_history_not_conflict(api, monkeypatch):
    project_id = create_analyzed(api, monkeypatch)
    from app.routes import clarifications
    monkeypatch.setattr(clarifications, "reanalyze", lambda original, previous, history: previous)
    form = api.get(f"/api/projects/{project_id}/clarifications").json()
    qid = form["questions"][0]["id"]
    first = api.post(f"/api/projects/{project_id}/responses", json={
        "form_revision": form["revision"], "idempotency_key": "correction-first-001",
        "answers": [{"question_id": qid, "value": "Initial answer."}]}).json()
    form2 = api.get(f"/api/projects/{project_id}/clarifications").json()
    result = api.post(f"/api/projects/{project_id}/responses", json={
        "form_revision": form2["revision"], "idempotency_key": "correction-second-01",
        "answers": [{"question_id": qid, "value": "Corrected answer.", "correction_of": first["response_id"]}]}).json()
    assert result["processing_state"] == "analyzed"
    history = api.get(f"/api/projects/{project_id}/responses").json()["responses"]
    assert len(history) == 2
    assert history[1]["answers"]["answers"][0]["correction_of"] == first["response_id"]


def test_explicit_non_applicability_is_validated_and_saved(api, monkeypatch):
    project_id = create_analyzed(api, monkeypatch)
    from app.routes import clarifications
    monkeypatch.setattr(clarifications, "reanalyze", lambda *args: (_ for _ in ()).throw(RuntimeError("offline")))
    form = api.get(f"/api/projects/{project_id}/clarifications").json()
    response = api.post(f"/api/projects/{project_id}/responses", json={
        "form_revision": form["revision"], "idempotency_key": "not-applicable-001",
        "answers": [{"question_id": form["questions"][0]["id"],
                     "value": "This project has no external data custody requirement.",
                     "not_applicable": True}]
    })
    assert response.json()["processing_state"] == "failed"
    record = api.get(f"/api/projects/{project_id}/responses").json()["responses"][0]
    assert record["answers"]["answers"][0]["not_applicable"] is True


@pytest.mark.parametrize("input_type,value,valid", [
    ("text", "answer", True), ("text", "   ", False),
    ("number", 3, True), ("number", "three", False),
    ("date", "2027-03-14", True), ("date", "next week", False),
    ("yes_no", False, True), ("yes_no", "yes", False),
    ("single_choice", "Other detail", True),
    ("multiple_choice", ["one"], True),
])
def test_typed_answer_validation(input_type, value, valid):
    from app.clarification_schemas import ClarificationQuestion
    from app.services.clarification_service import validate_answer
    question = ClarificationQuestion(id="Q1", requirement_ids=["R1"], category="General",
        text="Question?", reason="Reason", priority="medium", blocking=True,
        input_type=input_type, options=["one", "two"], allow_other=True)
    if valid:
        validate_answer(question, value, False)
    else:
        with pytest.raises(ValueError):
            validate_answer(question, value, False)
