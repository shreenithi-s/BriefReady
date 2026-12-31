from app.analysis_schemas import (
    ProjectAnalysis,
    Requirement
)
from app.services.uncertainty_radar import (
    build_uncertainty_radar
)


def make_requirement(
    id,
    status,
    applicability,
    category="General"
):
    return Requirement(
        id=id,
        category=category,
        name="Requirement " + id,
        description="Test requirement",
        status=status,
        applicability=applicability,
        source="ai_discovery",
        importance="medium",
        evidence=(
            ["Client confirmed this"]
            if status == "confirmed"
            else []
        ),
        clarification_question=(
            "Could you clarify this requirement?"
            if status != "confirmed"
            or applicability == "undetermined"
            else None
        )
    )


def make_analysis(requirements, uncertainties=None):
    return ProjectAnalysis(
        project_type="Specialized project",
        domain="Experimental research",
        summary="Test analysis",
        domain_uncertainties=uncertainties or [],
        requirements=requirements,
        deliverables=[]
    )


def test_all_status_groups():
    analysis = make_analysis([
        make_requirement("R1", "confirmed", "required"),
        make_requirement("R2", "unclear", "required"),
        make_requirement("R3", "missing", "required"),
        make_requirement("R4", "conflicting", "required")
    ])

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.counts.total == 4
    assert radar.counts.confirmed == 1
    assert radar.counts.unclear == 1
    assert radar.counts.missing == 1
    assert radar.counts.conflicting == 1
    assert radar.counts.blocking == 3


def test_required_missing_blocks():
    analysis = make_analysis([
        make_requirement("R1", "missing", "required")
    ])

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.has_blockers is True
    assert radar.blocking_requirements[0].id == "R1"


def test_optional_missing_does_not_block():
    analysis = make_analysis([
        make_requirement("R1", "missing", "optional")
    ])

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.has_blockers is False
    assert radar.has_unresolved_decisions is True
    assert radar.counts.unresolved_optional == 1


def test_undetermined_applicability_blocks():
    analysis = make_analysis([
        make_requirement("R1", "confirmed", "undetermined")
    ])

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.has_blockers is True
    assert radar.counts.undetermined == 1
    assert radar.counts.blocking == 1


def test_not_applicable_does_not_block():
    analysis = make_analysis([
        make_requirement("R1", "confirmed", "not_applicable")
    ])

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.has_blockers is False
    assert radar.counts.not_applicable == 1
    assert radar.counts.blocking == 0


def test_all_required_confirmed():
    analysis = make_analysis([
        make_requirement("R1", "confirmed", "required"),
        make_requirement("R2", "confirmed", "required")
    ])

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.has_blockers is False
    assert radar.has_unresolved_decisions is False


def test_domain_uncertainties_block():
    analysis = make_analysis(
        [make_requirement("R1", "confirmed", "required")],
        ["Unknown technical dependency"]
    )

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.has_blockers is True
    assert radar.has_unresolved_decisions is True


def test_dynamic_categories_preserved():
    analysis = make_analysis([
        make_requirement(
            "R1",
            "missing",
            "undetermined",
            "Underwater sensor calibration"
        )
    ])

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.groups.missing[0].category == (
        "Underwater sensor calibration"
    )


def test_original_evidence_preserved():
    requirement = make_requirement(
        "R1", "confirmed", "required"
    )

    analysis = make_analysis([requirement])
    radar = build_uncertainty_radar("P1", analysis)

    assert radar.groups.confirmed[0].evidence == (
        requirement.evidence
    )


def test_no_duplicate_blocking_requirements():
    analysis = make_analysis([
        make_requirement("R1", "missing", "undetermined")
    ])

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.counts.blocking == 1
    assert len(radar.blocking_requirements) == 1


def test_domain_uncertainty_duplicates_removed():
    analysis = make_analysis(
        [make_requirement("R1", "confirmed", "required")],
        ["Unknown dependency", "Unknown dependency", " "]
    )

    radar = build_uncertainty_radar("P1", analysis)

    assert radar.domain_uncertainties == [
        "Unknown dependency"
    ]


def test_analysis_is_not_modified():
    analysis = make_analysis([
        make_requirement("R1", "missing", "required")
    ])

    before = analysis.model_dump()
    build_uncertainty_radar("P1", analysis)

    assert analysis.model_dump() == before
