import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from fixture_identity import TEST_OWNER

from app.database import Base, get_db
from app.main import app
from app.models.project import Project, ClientResponse
from app.analysis_schemas import ProjectAnalysis, Requirement


@pytest.fixture
def api(test_identity):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(engine)

    Session = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    def override_db():
        with Session() as session:
            yield session

    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as client:
            yield client, Session
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def make_analysis(status="confirmed"):
    return ProjectAnalysis(
        project_type="Research platform",
        domain="Marine archaeology",
        summary="Fictional readiness test",
        domain_uncertainties=[],
        deliverables=[],
        requirements=[
            Requirement(
                id="R1",
                category="Data",
                name="Export format",
                description="Export research records",
                status=status,
                applicability="required",
                importance="high",
                source="client_request",
                evidence=["Export records as CSV"]
                if status == "confirmed" else [],
                clarification_question=None
                if status == "confirmed"
                else "Which export format is required?",
            )
        ],
    ).model_dump(mode="json")


def create_project(Session, stored_analysis=None, score=None):
    with Session() as db:
        project = Project(
            owner_id=TEST_OWNER,
            title="Readiness API test",
            original_request="Export records as CSV",
            status="analyzed" if stored_analysis else "draft",
            analysis=stored_analysis,
            readiness_score=score,
        )

        db.add(project)
        db.commit()
        return project.id


def test_readiness_missing_project(api):
    client, _ = api

    response = client.get(
        "/api/projects/nonexistent/readiness"
    )

    assert response.status_code == 404


def test_readiness_requires_analysis(api):
    client, Session = api
    project_id = create_project(Session)

    response = client.get(
        f"/api/projects/{project_id}/readiness"
    )

    assert response.status_code == 409


def test_invalid_stored_analysis(api):
    client, Session = api

    project_id = create_project(
        Session,
        {"invalid": True},
    )

    response = client.get(
        f"/api/projects/{project_id}/readiness"
    )

    assert response.status_code == 500


def test_readiness_success(api):
    client, Session = api

    project_id = create_project(
        Session,
        make_analysis(),
    )

    response = client.get(
        f"/api/projects/{project_id}/readiness"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["score"] == 100
    assert result["eligible_for_final_confirmation"]
    assert not result["blueprint_unlocked"]


def test_score_recalculates_from_latest_analysis(api):
    client, Session = api

    project_id = create_project(
        Session,
        make_analysis("missing"),
    )

    first = client.get(
        f"/api/projects/{project_id}/readiness"
    )

    assert first.json()["score"] == 0

    with Session() as db:
        project = db.get(Project, project_id)
        project.analysis = make_analysis()
        db.commit()

    second = client.get(
        f"/api/projects/{project_id}/readiness"
    )

    assert second.json()["score"] == 100


def test_pending_response_blocks_confirmation(api):
    client, Session = api

    project_id = create_project(
        Session,
        make_analysis(),
    )

    with Session() as db:
        row = ClientResponse(
            project_id=project_id,
            round_number=1,
            answers={
                "processing_state": "failed",
                "answers": [
                    {"skipped": False, "value": "Use JSON"}
                ],
            },
        )

        db.add(row)
        db.commit()
        response_id = row.id

    response = client.get(
        f"/api/projects/{project_id}/readiness"
    )

    result = response.json()

    assert response.status_code == 200
    assert result["score"] == 100
    assert not result["analysis_current"]
    assert not result["eligible_for_final_confirmation"]
    assert result["pending_response_ids"] == [response_id]

    with Session() as db:
        row = db.get(ClientResponse, response_id)
        row.answers = {
            **row.answers,
            "processing_state": "analyzed",
        }
        db.commit()

    updated = client.get(
        f"/api/projects/{project_id}/readiness"
    ).json()

    assert updated["analysis_current"]
    assert updated["eligible_for_final_confirmation"]


def test_project_detail_and_list_ignore_stale_score(api):
    client, Session = api

    project_id = create_project(
        Session,
        make_analysis("missing"),
        score=99,
    )

    detail = client.get(
        f"/api/projects/{project_id}"
    )

    assert detail.json()["readiness_score"] == 0

    projects = client.get("/api/projects").json()

    matching = next(
        item for item in projects
        if item["id"] == project_id
    )

    assert matching["readiness_score"] == 0


def test_readiness_endpoint_does_not_modify_database(api):
    client, Session = api

    project_id = create_project(
        Session,
        make_analysis(),
        score=25,
    )

    with Session() as db:
        project = db.get(Project, project_id)
        before_analysis = project.analysis
        before_updated_at = project.updated_at

    response = client.get(
        f"/api/projects/{project_id}/readiness"
    )

    assert response.status_code == 200
    assert response.json()["score"] == 100

    with Session() as db:
        project = db.get(Project, project_id)

        assert project.readiness_score == 25
        assert project.analysis == before_analysis
        assert project.updated_at == before_updated_at
        assert project.blueprint is None


def test_readiness_does_not_call_ai(api, monkeypatch):
    client, Session = api

    def unexpected_ai_call(*args, **kwargs):
        pytest.fail("Readiness must not call AI")

    monkeypatch.setattr(
        "app.routes.projects.analyze_request",
        unexpected_ai_call,
    )

    monkeypatch.setattr(
        "app.routes.clarifications.reanalyze",
        unexpected_ai_call,
    )

    project_id = create_project(
        Session,
        make_analysis(),
    )

    response = client.get(
        f"/api/projects/{project_id}/readiness"
    )

    assert response.status_code == 200
