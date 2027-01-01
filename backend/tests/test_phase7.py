import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from fixture_identity import TEST_OWNER

from app.database import Base, get_db
from app.main import app
from app.models.project import Project, ClientResponse
from app.analysis_schemas import ProjectAnalysis


ORIGINAL_REQUEST = (
    "Create a searchable archive of research notes."
)


@pytest.fixture
def harness(tmp_path, test_identity):
    engine = create_engine(
        "sqlite:///" + str(tmp_path / "phase7.db"),
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(engine)

    factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    def override_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as client:
            yield client, factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def make_analysis(status="confirmed"):
    return ProjectAnalysis.model_validate({
        "project_type": "application",
        "domain": "research archives",
        "summary": ORIGINAL_REQUEST,
        "domain_uncertainties": [],
        "deliverables": ["Searchable archive"],
        "requirements": [
            {
                "id": "REQ-001",
                "category": "Core functionality",
                "name": "Searchable archive",
                "description": ORIGINAL_REQUEST,
                "status": status,
                "applicability": "required",
                "source": "client_request",
                "importance": "high",
                "evidence": (
                    [ORIGINAL_REQUEST]
                    if status == "confirmed"
                    else []
                ),
                "clarification_question": (
                    None
                    if status == "confirmed"
                    else "Which search functions are required?"
                ),
            },
            {
                "id": "REQ-002",
                "category": "Optional features",
                "name": "Email alerts",
                "description": "Optional email alerts",
                "status": "missing",
                "applicability": "optional",
                "source": "ai_discovery",
                "importance": "low",
                "evidence": [],
                "clarification_question": (
                    "Are email alerts needed?"
                ),
            }
        ],
    })


def seed_project(factory, status="confirmed"):
    with factory() as db:
        project = Project(
            owner_id=TEST_OWNER,
            title="Research Archive Test",
            original_request=ORIGINAL_REQUEST,
            status="analyzed",
            analysis=make_analysis(
                status
            ).model_dump(mode="json"),
        )

        db.add(project)
        db.commit()

        return project.id


def confirm_project(client, project_id):
    url = f"/api/projects/{project_id}/confirmation"

    response = client.get(url)
    assert response.status_code == 200

    revision = response.json()["revision"]

    response = client.post(
        url,
        json={
            "revision": revision,
            "confirmed": True,
        },
    )

    assert response.status_code == 200

    return response.json()


def test_confirmation_requires_analysis(harness):
    client, factory = harness

    result = client.post(
        "/api/projects",
        json={
            "title": "Draft project",
            "original_request": ORIGINAL_REQUEST,
        },
    )

    project_id = result.json()["id"]

    response = client.get(
        f"/api/projects/{project_id}/confirmation"
    )

    assert response.status_code == 409


def test_confirmation_rejects_non_boolean_true(harness):
    client, factory = harness
    project_id = seed_project(factory)

    url = f"/api/projects/{project_id}/confirmation"

    revision = client.get(url).json()["revision"]

    for value in [False, 1, 0, "true", "yes", None]:
        result = client.post(
            url,
            json={
                "revision": revision,
                "confirmed": value,
            },
        )

        assert result.status_code == 422


def test_confirmation_100_percent_stays_locked(harness):
    client, factory = harness
    project_id = seed_project(factory)

    result = client.get(
        f"/api/projects/{project_id}/confirmation"
    ).json()

    assert result["eligible_for_final_confirmation"]
    assert not result["blueprint_unlocked"]
    assert result["confirmation_state"] == "unconfirmed"


def test_confirmation_unlocks_and_is_idempotent(harness):
    client, factory = harness
    project_id = seed_project(factory)

    first = confirm_project(client, project_id)
    second = confirm_project(client, project_id)

    assert first["blueprint_unlocked"]
    assert first["confirmation_state"] == "confirmed"
    assert first["confirmation"] == second["confirmation"]

    readiness = client.get(
        f"/api/projects/{project_id}/readiness"
    ).json()

    assert readiness["blueprint_unlocked"]


def test_confirmation_rejects_blockers(harness):
    client, factory = harness
    project_id = seed_project(factory, "unclear")

    url = f"/api/projects/{project_id}/confirmation"

    status = client.get(url).json()

    assert not status["eligible_for_final_confirmation"]

    response = client.post(
        url,
        json={
            "revision": status["revision"],
            "confirmed": True,
        },
    )

    assert response.status_code == 409


def test_confirmation_rejects_wrong_revision(harness):
    client, factory = harness
    project_id = seed_project(factory)

    response = client.post(
        f"/api/projects/{project_id}/confirmation",
        json={
            "revision": "0" * 64,
            "confirmed": True,
        },
    )

    assert response.status_code == 409


def test_confirmation_becomes_stale_after_analysis_change(harness):
    client, factory = harness
    project_id = seed_project(factory)

    old = confirm_project(client, project_id)

    with factory() as db:
        project = db.get(Project, project_id)
        project.analysis = make_analysis(
            "unclear"
        ).model_dump(mode="json")
        db.commit()

    current = client.get(
        f"/api/projects/{project_id}/confirmation"
    ).json()

    assert current["revision"] != old["revision"]
    assert current["confirmation_state"] == "stale"
    assert not current["blueprint_unlocked"]


def test_confirmation_storage_not_exposed(harness):
    client, factory = harness
    project_id = seed_project(factory)

    confirm_project(client, project_id)

    response = client.get(
        f"/api/projects/{project_id}"
    )

    assert response.status_code == 200
    assert response.json()["blueprint"] is None

from app.blueprint_schemas import BlueprintPlan
from app.services.blueprint_service import (
    BlueprintError,
    build_confirmed_scope,
    validate_blueprint,
)


def make_plan():
    return BlueprintPlan.model_validate({
        "objective": "Deliver the confirmed research archive",
        "implementation_strategy": (
            "Implement and verify search functionality."
        ),
        "tasks": [
            {
                "id": "TASK-001",
                "title": "Build archive",
                "action": "Implement the research note archive.",
                "requirement_ids": ["REQ-001"],
                "depends_on": [],
                "acceptance_checks": [
                    "Research notes can be stored."
                ],
            },
            {
                "id": "TASK-002",
                "title": "Implement search",
                "action": "Enable searching the archived notes.",
                "requirement_ids": ["REQ-001"],
                "depends_on": ["TASK-001"],
                "acceptance_checks": [
                    "Stored research notes are searchable."
                ],
            },
        ],
        "milestones": [
            {
                "title": "Archive implementation",
                "objective": "Complete note storage.",
                "task_ids": ["TASK-001"],
            },
            {
                "title": "Search implementation",
                "objective": "Complete search functionality.",
                "task_ids": ["TASK-002"],
            },
        ],
        "deliverables": [
            {
                "title": "Searchable archive",
                "description": "Working research note archive",
                "requirement_ids": ["REQ-001"],
                "acceptance_criteria": [
                    "Users can find archived notes."
                ],
            }
        ],
        "risks": [],
        "recommendations": [],
    })


def test_blueprint_scope_excludes_optional_requirements():
    scope = build_confirmed_scope(make_analysis())

    assert [item.id for item in scope] == ["REQ-001"]


def test_blueprint_scope_preserves_evidence():
    scope = build_confirmed_scope(make_analysis())

    assert scope[0].evidence == [ORIGINAL_REQUEST]


def test_blueprint_scope_rejects_empty_confirmed_scope():
    with pytest.raises(BlueprintError):
        build_confirmed_scope(make_analysis("unclear"))


def test_blueprint_valid_plan():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    assert validate_blueprint(plan, scope) == plan


def test_blueprint_unknown_requirement():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    plan.tasks[0].requirement_ids = ["REQ-999"]

    with pytest.raises(BlueprintError):
        validate_blueprint(plan, scope)


def test_blueprint_optional_feature_rejected():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    plan.tasks[0].requirement_ids = ["REQ-002"]

    with pytest.raises(BlueprintError):
        validate_blueprint(plan, scope)


def test_blueprint_missing_requirement_coverage():
    scope = build_confirmed_scope(make_analysis())
    scope.append(
        scope[0].model_copy(update={"id": "REQ-003"})
    )

    with pytest.raises(BlueprintError):
        validate_blueprint(make_plan(), scope)


def test_blueprint_duplicate_task_ids():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    plan.tasks[1].id = plan.tasks[0].id

    with pytest.raises(BlueprintError):
        validate_blueprint(plan, scope)


def test_blueprint_unknown_dependency():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    plan.tasks[1].depends_on = ["TASK-999"]

    with pytest.raises(BlueprintError):
        validate_blueprint(plan, scope)


def test_blueprint_circular_dependency():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    plan.tasks[0].depends_on = ["TASK-002"]

    with pytest.raises(BlueprintError):
        validate_blueprint(plan, scope)


def test_blueprint_invalid_milestone_order():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    plan.milestones.reverse()

    with pytest.raises(BlueprintError):
        validate_blueprint(plan, scope)


def test_blueprint_missing_milestone_task():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    plan.milestones.pop()

    with pytest.raises(BlueprintError):
        validate_blueprint(plan, scope)


def test_blueprint_empty_acceptance_checks():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    plan.tasks[0].acceptance_checks = []

    with pytest.raises(BlueprintError):
        validate_blueprint(plan, scope)


def test_blueprint_missing_deliverables():
    scope = build_confirmed_scope(make_analysis())
    plan = make_plan()

    plan.deliverables = []

    with pytest.raises(BlueprintError):
        validate_blueprint(plan, scope)

from datetime import datetime, timedelta, timezone
from app.routes import blueprints as blueprint_routes


def test_blueprint_api_requires_confirmation(
    harness,
    monkeypatch,
):
    client, factory = harness
    project_id = seed_project(factory)

    def unexpected_ai(*args, **kwargs):
        pytest.fail("Unconfirmed project called AI")

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        unexpected_ai,
    )

    url = f"/api/projects/{project_id}/blueprint"

    status = client.get(url).json()

    assert status["state"] == "locked"

    result = client.post(
        url,
        json={"revision": status["revision"]},
    )

    assert result.status_code == 409


def test_blueprint_api_generates_and_caches(
    harness,
    monkeypatch,
):
    client, factory = harness
    project_id = seed_project(factory)

    confirmation = confirm_project(client, project_id)

    calls = []

    def fake_generate(project_type, domain, scope):
        calls.append(scope)
        return make_plan()

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        fake_generate,
    )

    url = f"/api/projects/{project_id}/blueprint"
    body = {"revision": confirmation["revision"]}

    before = client.get(url).json()

    assert before["state"] == "not_generated"
    assert not calls

    first = client.post(url, json=body)

    assert first.status_code == 200
    assert first.json()["state"] == "generated"

    second = client.post(url, json=body)
    fetched = client.get(url)

    assert second.json() == first.json()
    assert fetched.json() == first.json()
    assert len(calls) == 1


def test_blueprint_api_rejects_stale_revision(
    harness,
    monkeypatch,
):
    client, factory = harness
    project_id = seed_project(factory)

    confirm_project(client, project_id)

    def unexpected_ai(*args, **kwargs):
        pytest.fail("Stale revision called AI")

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        unexpected_ai,
    )

    response = client.post(
        f"/api/projects/{project_id}/blueprint",
        json={"revision": "0" * 64},
    )

    assert response.status_code == 409


def test_blueprint_api_failure_preserves_confirmation(
    harness,
    monkeypatch,
):
    client, factory = harness
    project_id = seed_project(factory)

    confirmation = confirm_project(client, project_id)
    body = {"revision": confirmation["revision"]}

    def failed_generate(*args):
        raise BlueprintError("Simulated upstream error")

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        failed_generate,
    )

    url = f"/api/projects/{project_id}/blueprint"

    response = client.post(url, json=body)

    assert response.status_code == 503

    status = client.get(url).json()

    assert status["blueprint_unlocked"]
    assert status["state"] == "not_generated"

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        lambda *args: make_plan(),
    )

    retry = client.post(url, json=body)

    assert retry.status_code == 200
    assert retry.json()["state"] == "generated"


def test_blueprint_api_rejects_invalid_generated_plan(
    harness,
    monkeypatch,
):
    client, factory = harness
    project_id = seed_project(factory)

    confirmation = confirm_project(client, project_id)

    plan = make_plan()
    plan.tasks[0].requirement_ids = ["REQ-999"]

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        lambda *args: plan,
    )

    url = f"/api/projects/{project_id}/blueprint"

    response = client.post(
        url,
        json={"revision": confirmation["revision"]},
    )

    assert response.status_code == 503

    assert client.get(url).json()["blueprint"] is None


def test_blueprint_api_old_plan_becomes_stale(
    harness,
    monkeypatch,
):
    client, factory = harness
    project_id = seed_project(factory)

    confirmation = confirm_project(client, project_id)

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        lambda *args: make_plan(),
    )

    url = f"/api/projects/{project_id}/blueprint"

    result = client.post(
        url,
        json={"revision": confirmation["revision"]},
    )

    assert result.status_code == 200

    with factory() as db:
        project = db.get(Project, project_id)
        project.analysis = make_analysis(
            "unclear"
        ).model_dump(mode="json")
        db.commit()

    status = client.get(url).json()

    assert status["state"] == "stale"
    assert status["blueprint"] is None
    assert not status["blueprint_unlocked"]


def test_blueprint_api_concurrent_change_is_safe(
    harness,
    monkeypatch,
):
    client, factory = harness
    project_id = seed_project(factory)

    confirmation = confirm_project(client, project_id)

    def change_analysis_during_generation(*args):
        with factory() as db:
            project = db.get(Project, project_id)
            project.analysis = make_analysis(
                "unclear"
            ).model_dump(mode="json")
            db.commit()

        return make_plan()

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        change_analysis_during_generation,
    )

    url = f"/api/projects/{project_id}/blueprint"

    response = client.post(
        url,
        json={"revision": confirmation["revision"]},
    )

    assert response.status_code == 409
    assert client.get(url).json()["blueprint"] is None


def test_blueprint_api_active_generation_blocks_duplicate(
    harness,
    monkeypatch,
):
    client, factory = harness
    project_id = seed_project(factory)

    confirmation = confirm_project(client, project_id)

    with factory() as db:
        project = db.get(Project, project_id)
        storage = dict(project.blueprint)

        storage["generation"] = {
            "revision": confirmation["revision"],
            "token": "existing-attempt",
            "started_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        project.blueprint = storage
        db.commit()

    def unexpected_ai(*args):
        pytest.fail("Duplicate request called AI")

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        unexpected_ai,
    )

    url = f"/api/projects/{project_id}/blueprint"

    assert client.get(url).json()["state"] == "generating"

    response = client.post(
        url,
        json={"revision": confirmation["revision"]},
    )

    assert response.status_code == 409


def test_blueprint_api_expired_generation_can_retry(
    harness,
    monkeypatch,
):
    client, factory = harness
    project_id = seed_project(factory)

    confirmation = confirm_project(client, project_id)

    with factory() as db:
        project = db.get(Project, project_id)
        storage = dict(project.blueprint)

        storage["generation"] = {
            "revision": confirmation["revision"],
            "token": "expired-attempt",
            "started_at": (
                datetime.now(timezone.utc)
                - timedelta(minutes=15)
            ).isoformat(),
        }

        project.blueprint = storage
        db.commit()

    monkeypatch.setattr(
        blueprint_routes,
        "generate_blueprint",
        lambda *args: make_plan(),
    )

    response = client.post(
        f"/api/projects/{project_id}/blueprint",
        json={"revision": confirmation["revision"]},
    )

    assert response.status_code == 200
    assert response.json()["state"] == "generated"


def test_confirmation_pending_response_blocks(harness):
    client, factory = harness
    project_id = seed_project(factory)

    with factory() as db:
        db.add(
            ClientResponse(
                project_id=project_id,
                round_number=1,
                answers={
                    "processing_state": "failed",
                    "answers": [
                        {
                            "question_id": "QUESTION-001",
                            "value": "A new requirement",
                            "skipped": False,
                            "not_applicable": False,
                        }
                    ],
                },
            )
        )

        db.commit()

    response = client.get(
        f"/api/projects/{project_id}/confirmation"
    )

    assert response.status_code == 200
    assert not response.json()[
        "eligible_for_final_confirmation"
    ]
