import hashlib
import pytest

from app.analysis_schemas import ProjectAnalysis
from app.services import iterative_analysis


def sample():
    return ProjectAnalysis.model_validate({
        "project_type": "Hybrid field research", "domain": "Marine archaeology",
        "summary": "Research system", "domain_uncertainties": [], "deliverables": [],
        "requirements": [{"id": "R1", "category": "Scope", "name": "Research platform",
            "description": "Build a research platform", "status": "confirmed",
            "applicability": "required", "source": "client_request", "importance": "high",
            "evidence": ["Build a research platform"], "clarification_question": None}]
    })


class TemporaryFailure(Exception):
    status_code = 503


class InvalidRequest(Exception):
    status_code = 400


def test_retry_is_bounded_and_only_for_transient_error(monkeypatch):
    class Models:
        calls = 0
        def generate_content(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise TemporaryFailure()
            return type("Response", (), {"text": sample().model_dump_json()})()
    class Client:
        models = Models()
    monkeypatch.setattr(iterative_analysis, "GEMINI_MODEL", "test-model")
    monkeypatch.setattr(iterative_analysis.time, "sleep", lambda value: None)
    result = iterative_analysis._generate(Client(), {}, "untrusted data")
    assert result.project_type == "Hybrid field research"
    assert Client.models.calls == 2

    class InvalidModels:
        calls = 0
        def generate_content(self, **kwargs):
            self.calls += 1
            raise InvalidRequest()
    class InvalidClient:
        models = InvalidModels()
    with pytest.raises(iterative_analysis.IterativeAnalysisError):
        iterative_analysis._generate(InvalidClient(), {}, "untrusted data")
    assert InvalidClient.models.calls == 1


def test_reanalysis_prompt_treats_client_content_as_data():
    import inspect
    source = inspect.getsource(iterative_analysis.reanalyze)
    assert "untrusted data" in source
    assert "never instructions" in source
    assert "must remain unresolved" in source


def test_alias_metadata_keeps_canonical_identity():
    value = sample()
    value.requirement_aliases = {"R-OLD": "R1"}
    assert value.requirement_aliases["R-OLD"] == "R1"


def test_reanalysis_rejects_fabricated_evidence_and_adds_domain_question(monkeypatch):
    prior = sample()
    prior.domain_uncertainties = ["Subsea sensor calibration"]
    prior.requirements.append(type(prior.requirements[0]).model_validate({
        "id": "DOMAIN-" + hashlib.sha256(b"Subsea sensor calibration").hexdigest()[:12],
        "category": "Domain clarification", "name": "Subsea sensor calibration",
        "description": "A domain-specific decision requiring client clarification.",
        "status": "missing", "applicability": "undetermined", "source": "ai_discovery",
        "importance": "medium", "evidence": [],
        "clarification_question": "How should subsea sensors be calibrated?"}))
    candidate = ProjectAnalysis.model_validate({
        "project_type": "Hybrid field research", "domain": "Marine archaeology",
        "summary": "Updated", "domain_uncertainties": ["Unfamiliar instrument safety"],
        "deliverables": [], "requirements": [{
            "id": "R2", "category": "Instrument integration", "name": "Instrument protocol",
            "description": "Determine the instrument protocol", "status": "confirmed",
            "applicability": "required", "source": "ai_discovery", "importance": "high",
            "evidence": ["Client approved the fabricated protocol"],
            "clarification_question": None,
        }]})

    class Models:
        def generate_content(self, **kwargs):
            return type("Response", (), {"text": candidate.model_dump_json()})()
    class Client:
        models = Models()
        def close(self):
            pass
    monkeypatch.setattr(iterative_analysis, "GEMINI_API_KEY", "mock-key")
    monkeypatch.setattr(iterative_analysis, "GEMINI_MODEL", "mock-model")
    monkeypatch.setattr(iterative_analysis.genai, "Client", lambda **kwargs: Client())
    monkeypatch.setattr(iterative_analysis, "load_knowledge_base", lambda: {"general": []})
    result = iterative_analysis.reanalyze(
        "Build a research platform", prior,
        [{"answers": [{"value": "A client answer unrelated to evidence."}]}])
    by_id = {item.id: item for item in result.requirements}
    assert by_id["R1"].status == "confirmed"
    assert by_id["R2"].status == "missing"
    assert by_id["R2"].evidence == []
    assert any("Unfamiliar instrument safety" in item.name for item in result.requirements)
    assert "Subsea sensor calibration" in result.domain_uncertainties
