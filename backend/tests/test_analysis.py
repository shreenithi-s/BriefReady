import pytest

from pydantic import ValidationError

from app.analysis_schemas import (
    Requirement,
    ProjectAnalysis
)

from app.services.gemini_service import (
    validate_evidence,
    AnalysisError
)

from app.services.knowledge_base import (
    load_knowledge_base
)


def sample_requirement():
    return {
        "id": "R1",
        "category": "Specialized visualization",
        "name": "3D model viewer",
        "description": "Display interactive 3D models",
        "status": "confirmed",
        "applicability": "required",
        "source": "client_request",
        "importance": "high",
        "evidence": ["interactive 3D models"],
        "clarification_question": None
    }


def sample_analysis(requirement):
    return ProjectAnalysis(
        project_type="Research collaboration platform",
        domain="Underwater archaeology",
        summary="A specialized research platform",
        domain_uncertainties=[],
        requirements=[requirement],
        deliverables=[]
    )


def test_knowledge_base_loaded():
    kb = load_knowledge_base()
    assert "general" in kb
    assert "website" in kb


def test_open_ended_project_type():
    requirement = Requirement(**sample_requirement())
    analysis = sample_analysis(requirement)

    assert analysis.domain == "Underwater archaeology"


def test_confirmed_requires_evidence():
    data = sample_requirement()
    data["evidence"] = []

    with pytest.raises(ValidationError):
        Requirement(**data)


def test_fabricated_evidence_rejected():
    requirement = Requirement(**sample_requirement())
    analysis = sample_analysis(requirement)

    with pytest.raises(AnalysisError):
        validate_evidence(
            analysis,
            "Build a simple bakery website"
        )


def test_valid_evidence_accepted():
    requirement = Requirement(**sample_requirement())
    analysis = sample_analysis(requirement)

    result = validate_evidence(
        analysis,
        "Build a platform with interactive 3D models"
    )

    assert result == analysis


def test_missing_requirement_needs_question():
    data = sample_requirement()
    data["status"] = "missing"
    data["evidence"] = []

    with pytest.raises(ValidationError):
        Requirement(**data)


def test_dynamic_requirement_discovery_supported():
    data = sample_requirement()

    data.update({
        "name": "Shipwreck location privacy",
        "category": "Archaeological data protection",
        "status": "missing",
        "source": "ai_discovery",
        "applicability": "undetermined",
        "evidence": [],
        "clarification_question":
            "Should sensitive shipwreck locations be hidden?"
    })

    requirement = Requirement(**data)

    assert requirement.source == "ai_discovery"
    assert requirement.applicability == "undetermined"


def test_gemini_wire_schema_excludes_phase5_persistence_metadata():
    from app.analysis_schemas import GeminiProjectAnalysis
    fields = GeminiProjectAnalysis.model_json_schema()["properties"]
    assert set(fields) == {
        "project_type", "domain", "summary", "domain_uncertainties",
        "requirements", "deliverables",
    }


def test_analysis_failure_logs_stage_and_status_without_sensitive_content(monkeypatch, caplog):
    from app.services import gemini_service

    class UpstreamFailure(Exception):
        status_code = 400

        def __str__(self):
            return "secret-key and raw client request must not be logged"

    class Models:
        def generate_content(self, **kwargs):
            raise UpstreamFailure()

    class FakeClient:
        models = Models()

        def close(self):
            pass

    monkeypatch.setattr(gemini_service, "GEMINI_API_KEY", "not-a-real-test-key")
    monkeypatch.setattr(gemini_service, "GEMINI_MODEL", "mock-model")
    monkeypatch.setattr(gemini_service, "load_knowledge_base", lambda: {})
    monkeypatch.setattr(gemini_service.genai, "Client", lambda **kwargs: FakeClient())
    caplog.set_level("ERROR", logger=gemini_service.__name__)

    with pytest.raises(AnalysisError):
        gemini_service.analyze_request("fictional request content")

    output = caplog.text
    assert "stage=initial_generation" in output
    assert "exception_type=UpstreamFailure" in output
    assert "upstream_status=400" in output
    assert "secret-key" not in output
    assert "fictional request content" not in output
