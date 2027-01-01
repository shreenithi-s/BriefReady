import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db

@pytest.fixture
def client(test_identity):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine)

    def override_db():
        with TestSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()

def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_create_project(client):
    response = client.post("/api/projects", json={
        "title": "Website Project",
        "original_request": "Build a modern website quickly"
    })

    assert response.status_code == 201
    assert response.json()["status"] == "draft"
    assert response.json()["readiness_score"] is None
    assert response.json()["analysis"] is None

def test_create_project_preserves_exact_request_text(client):
    original = " \tनमस्ते — archive pilot\r\nBudget: ₹50,000\n  "
    response = client.post("/api/projects", json={
        "title": "  Archive  ",
        "original_request": original,
    })
    assert response.status_code == 201
    project = response.json()
    assert project["title"] == "Archive"
    assert project["original_request"] == original
    assert client.get(f"/api/projects/{project['id']}").json()["original_request"] == original


@pytest.mark.parametrize("original", ["   \n\t", " \n AB  ", "A" * 20001])
def test_create_project_rejects_invalid_request_length(client, original):
    response = client.post("/api/projects", json={
        "title": "Archive",
        "original_request": original,
    })
    assert response.status_code == 422


def test_project_history(client):
    created = client.post("/api/projects", json={
        "title": "Test Project",
        "original_request": "Create an online store"
    }).json()

    response = client.get("/api/projects")
    assert response.status_code == 200
    assert any(p["id"] == created["id"] for p in response.json())

    detail = client.get("/api/projects/" + created["id"])
    assert detail.status_code == 200
    assert detail.json()["title"] == "Test Project"

def test_missing_project(client):
    response = client.get("/api/projects/invalid-id")
    assert response.status_code == 404

def test_invalid_input(client):
    response = client.post("/api/projects", json={
        "title": "",
        "original_request": ""
    })
    assert response.status_code == 422


def test_radar_missing_project(client):
    response = client.get(
        "/api/projects/invalid-id/radar"
    )
    assert response.status_code == 404


def test_radar_requires_analysis(client):
    created = client.post("/api/projects", json={
        "title": "Radar Test",
        "original_request": "Build a website"
    }).json()

    response = client.get(
        "/api/projects/" + created["id"] + "/radar"
    )

    assert response.status_code == 409


def test_radar_success(client, monkeypatch):
    from app.analysis_schemas import ProjectAnalysis
    from app.routes import projects

    analysis = ProjectAnalysis.model_validate({
        "project_type": "Website",
        "domain": "Retail",
        "summary": "Retail website project",
        "domain_uncertainties": [],
        "deliverables": ["Website"],
        "requirements": [
            {
                "id": "R1",
                "category": "Scope",
                "name": "Website",
                "description": "Build a website",
                "status": "confirmed",
                "applicability": "required",
                "source": "client_request",
                "importance": "high",
                "evidence": ["Build a website"],
                "clarification_question": None
            },
            {
                "id": "R2",
                "category": "Timeline",
                "name": "Deadline",
                "description": "Delivery deadline",
                "status": "missing",
                "applicability": "required",
                "source": "knowledge_base",
                "importance": "high",
                "evidence": [],
                "clarification_question": "When is delivery due?"
            }
        ]
    })

    monkeypatch.setattr(
        projects,
        "analyze_request",
        lambda request: analysis
    )

    created = client.post("/api/projects", json={
        "title": "Radar Integration",
        "original_request": "Build a website"
    }).json()

    project_id = created["id"]

    analyzed = client.post(
        "/api/projects/" + project_id + "/analyze"
    )

    assert analyzed.status_code == 200

    response = client.get(
        "/api/projects/" + project_id + "/radar"
    )

    assert response.status_code == 200

    radar = response.json()

    assert radar["project_id"] == project_id
    assert radar["counts"]["total"] == 2
    assert radar["counts"]["confirmed"] == 1
    assert radar["counts"]["missing"] == 1
    assert radar["counts"]["blocking"] == 1
    assert radar["has_blockers"] is True
    assert radar["blocking_requirements"][0]["id"] == "R2"
