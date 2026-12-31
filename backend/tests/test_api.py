import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db

@pytest.fixture
def client():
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
