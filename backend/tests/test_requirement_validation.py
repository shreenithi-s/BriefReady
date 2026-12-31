from app.analysis_schemas import Requirement, ProjectAnalysis
from app.services.requirement_validation import (
    normalize_requirement,
    refine_analysis
)


def make_requirement(**changes):
    data = {
        "id": "REQ-001",
        "category": "Technical decision",
        "name": "External integration",
        "description": "Determine integration requirements",
        "status": "missing",
        "applicability": "undetermined",
        "source": "ai_discovery",
        "importance": "medium",
        "evidence": [],
        "clarification_question": "Is external integration needed?"
    }

    data.update(changes)
    return Requirement(**data)


def make_analysis(requirements, uncertainties=None):
    return ProjectAnalysis(
        project_type="Specialized platform",
        domain="Research",
        summary="A research platform",
        domain_uncertainties=uncertainties or [],
        requirements=requirements,
        deliverables=[]
    )


def test_unmentioned_information_is_missing():
    item = make_requirement(status="unclear")
    result = normalize_requirement(item)
    assert result["status"] == "missing"


def test_unsupported_required_becomes_undetermined():
    item = make_requirement(applicability="required")
    result = normalize_requirement(item)
    assert result["applicability"] == "undetermined"


def test_confirmed_client_requirement_preserved():
    item = make_requirement(
        name="Research platform",
        status="confirmed",
        applicability="required",
        source="client_request",
        evidence=["research platform"],
        clarification_question=None
    )

    result = normalize_requirement(item)

    assert result["status"] == "confirmed"
    assert result["applicability"] == "required"


def test_dropped_discovery_preserved():
    original = make_requirement(
        id="REQ-002",
        name="Specialized data formats"
    )

    current = make_requirement()

    draft = make_analysis([current, original])
    reviewed = make_analysis([current])

    result = refine_analysis(
        draft,
        reviewed,
        "Build a research platform"
    )

    names = [item.name for item in result.requirements]

    assert "Specialized data formats" in names


def test_domain_uncertainty_creates_question():
    item = make_requirement()

    analysis = make_analysis(
        [item],
        ["Scientific data ownership"]
    )

    result = refine_analysis(
        analysis,
        analysis,
        "Build a research platform"
    )

    assert any(
        "Scientific data ownership" in
        (item.clarification_question or "")
        for item in result.requirements
    )


def test_duplicate_names_removed():
    first = make_requirement()
    second = make_requirement(id="REQ-002")

    draft = make_analysis([first, second])
    reviewed = make_analysis([first, second])

    result = refine_analysis(
        draft,
        reviewed,
        "Build a research platform"
    )

    assert len(result.requirements) == 1


def test_requirement_ids_remain_unique():
    first = make_requirement(name="First decision")
    second = make_requirement(name="Second decision")

    result = refine_analysis(
        make_analysis([second]),
        make_analysis([first]),
        "Build a research platform"
    )

    ids = [item.id for item in result.requirements]

    assert len(ids) == len(set(ids))


def test_unsupported_dropped_evidence_not_restored():
    current = make_requirement()

    dropped = make_requirement(
        id="REQ-002",
        name="Unsupported feature",
        status="unclear",
        evidence=["Invented client statement"]
    )

    result = refine_analysis(
        make_analysis([current, dropped]),
        make_analysis([current]),
        "Build a research platform"
    )

    assert len(result.requirements) == 1
