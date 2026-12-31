import pytest

from app.analysis_schemas import ProjectAnalysis, Requirement
from app.services.readiness_service import build_project_readiness


def requirement(
    identity,
    status="confirmed",
    applicability="required",
    importance="medium",
    category="General",
):
    return Requirement(
        id=identity,
        category=category,
        name=f"Requirement {identity}",
        description=f"Description for {identity}",
        status=status,
        applicability=applicability,
        source="client_request",
        importance=importance,
        evidence=["Client evidence"] if status == "confirmed" else [],
        clarification_question=(
            "Could you clarify this requirement?"
            if status != "confirmed" or applicability == "undetermined"
            else None
        ),
    )


def analysis(items, uncertainties=None, aliases=None, groups=None):
    return ProjectAnalysis(
        project_type="Research platform",
        domain="Experimental marine archaeology",
        summary="A fictional project for automated testing.",
        requirements=items,
        domain_uncertainties=uncertainties or [],
        deliverables=[],
        requirement_aliases=aliases or {},
        clarification_groups=groups or [],
    )


def readiness(items, **kwargs):
    return build_project_readiness(
        "test-project",
        analysis(items, **kwargs),
    )


def test_weighted_score_accuracy():
    result = readiness([
        requirement("R1", importance="high"),
        requirement("R2", "missing", importance="high"),
        requirement("R3", importance="medium"),
        requirement("R4", "unclear", importance="low"),
        requirement("R5", "missing", "undetermined"),
    ])

    assert result.earned_weight == 5
    assert result.possible_weight == 11
    assert result.score == 45.45
    assert result.has_blockers
    assert not result.eligible_for_final_confirmation


def test_all_required_confirmed():
    result = readiness([
        requirement("R1", importance="high"),
        requirement("R2", importance="low"),
    ])

    assert result.score == 100
    assert not result.has_blockers
    assert result.eligible_for_final_confirmation
    assert not result.blueprint_unlocked


@pytest.mark.parametrize(
    "status",
    ["missing", "unclear", "conflicting"],
)
def test_unresolved_required_receives_zero(status):
    result = readiness([
        requirement("R1", status),
    ])

    assert result.score == 0
    assert result.unresolved_required == 1
    assert result.has_blockers
    assert not result.eligible_for_final_confirmation


def test_confirmed_but_undetermined_still_blocks():
    result = readiness([
        requirement("R1"),
        requirement("R2", "confirmed", "undetermined"),
    ])

    assert result.score == 50
    assert result.undetermined == 1
    assert result.has_blockers


def test_optional_requirements_excluded():
    result = readiness([
        requirement("R1"),
        requirement("R2", "missing", "optional", "high"),
        requirement("R3", "confirmed", "optional"),
    ])

    assert result.score == 100
    assert result.possible_weight == 2
    assert len(result.optional_unresolved) == 1
    assert result.categories[0].optional_count == 2
    assert not result.has_blockers


def test_non_applicable_excluded():
    result = readiness([
        requirement("R1"),
        requirement("R2", "confirmed", "not_applicable", "high"),
    ])

    assert result.score == 100
    assert result.possible_weight == 2
    assert result.not_applicable_count == 1


def test_no_scored_requirements_is_not_ready():
    result = readiness([
        requirement("R1", "confirmed", "optional"),
        requirement("R2", "confirmed", "not_applicable"),
    ])

    assert result.score is None
    assert result.possible_weight == 0
    assert result.has_blockers
    assert not result.eligible_for_final_confirmation


def test_domain_uncertainty_blocks_even_at_100():
    result = readiness(
        [requirement("R1")],
        uncertainties=["Archival ownership remains unknown"],
    )

    assert result.score == 100
    assert result.has_blockers
    assert not result.eligible_for_final_confirmation


def test_category_scores_are_weighted():
    result = readiness([
        requirement("R1", importance="high", category="Security"),
        requirement("R2", "missing", importance="low", category="Security"),
        requirement("R3", "missing", category="Sonar calibration"),
        requirement("R4", "missing", "optional", category="Enhancements"),
    ])

    categories = {
        item.category: item
        for item in result.categories
    }

    assert categories["Security"].score == 75
    assert categories["Sonar calibration"].score == 0
    assert categories["Enhancements"].score is None
    assert result.score == 50


def test_aliases_are_not_counted_twice():
    result = readiness(
        [requirement("R1", importance="high")],
        aliases={"OLD-R1": "R1", "DUP-R1": "R1"},
    )

    assert result.total_requirements == 1
    assert result.scored_requirements == 1
    assert result.canonical_alias_count == 2
    assert result.possible_weight == 3


def test_grouped_questions_do_not_hide_requirements():
    result = readiness(
        [
            requirement("R1"),
            requirement("R2", "missing"),
        ],
        groups=[["R1", "R2"]],
    )

    assert result.scored_requirements == 2
    assert result.score == 50
    assert result.has_blockers


@pytest.mark.parametrize(
    "state",
    ["processing", "failed", "saved"],
)
def test_unprocessed_responses_block_confirmation(state):
    result = build_project_readiness(
        "test-project",
        analysis([requirement("R1")]),
        response_records=[
            {
                "id": "response-1",
                "answers": {
                    "processing_state": state,
                    "answers": [
                        {"skipped": False, "value": "New decision"}
                    ],
                },
            }
        ],
    )

    assert result.score == 100
    assert not result.analysis_current
    assert result.pending_response_ids == ["response-1"]
    assert result.has_blockers
    assert not result.eligible_for_final_confirmation


def test_analyzed_responses_do_not_block():
    result = build_project_readiness(
        "test-project",
        analysis([requirement("R1")]),
        response_records=[
            {
                "id": "response-1",
                "answers": {
                    "processing_state": "analyzed",
                    "answers": [{"skipped": False}],
                },
            }
        ],
    )

    assert result.analysis_current
    assert result.pending_response_ids == []
    assert result.eligible_for_final_confirmation


def test_explicit_skips_do_not_create_processing_blocker():
    result = build_project_readiness(
        "test-project",
        analysis([requirement("R1")]),
        response_records=[
            {
                "id": "response-1",
                "answers": {
                    "processing_state": "saved",
                    "answers": [{"skipped": True}],
                },
            }
        ],
    )

    assert result.analysis_current
    assert result.pending_response_ids == []


def test_unknown_response_state_blocks_conservatively():
    result = build_project_readiness(
        "test-project",
        analysis([requirement("R1")]),
        response_records=[
            {
                "id": "response-1",
                "answers": {"answers": []},
            }
        ],
    )

    assert not result.analysis_current
    assert not result.eligible_for_final_confirmation


def test_dynamic_discovery_can_reduce_readiness():
    initial = readiness([
        requirement("R1", importance="high"),
    ])

    updated = readiness([
        requirement("R1", importance="high"),
        requirement(
            "R2",
            "missing",
            "undetermined",
            "high",
            "Underwater sensor calibration",
        ),
    ])

    assert initial.score == 100
    assert updated.score == 50
    assert updated.has_blockers


def test_confirming_requirement_increases_readiness():
    initial = readiness([
        requirement("R1"),
        requirement("R2", "missing"),
    ])

    updated = readiness([
        requirement("R1"),
        requirement("R2"),
    ])

    assert initial.score == 50
    assert updated.score == 100
    assert updated.eligible_for_final_confirmation


def test_analysis_is_not_modified():
    original = analysis([
        requirement("R1"),
        requirement("R2", "missing"),
    ])

    snapshot = original.model_dump(mode="json")

    build_project_readiness("test-project", original)

    assert original.model_dump(mode="json") == snapshot


def test_score_is_deterministic():
    original = analysis([
        requirement("R1", importance="high"),
        requirement("R2", "missing"),
    ])

    first = build_project_readiness("test-project", original)
    second = build_project_readiness("test-project", original)

    assert first.model_dump() == second.model_dump()


def test_rounded_score_cannot_override_blockers():
    items = [
        requirement(f"R{i}", importance="high")
        for i in range(7000)
    ]

    items.append(
        requirement("UNRESOLVED", "missing", importance="low")
    )

    result = readiness(items)

    assert result.score == 100
    assert result.earned_weight < result.possible_weight
    assert result.has_blockers
    assert not result.eligible_for_final_confirmation
    assert not result.blueprint_unlocked


def test_multiple_response_rounds():
    result = build_project_readiness(
        "test-project",
        analysis([requirement("R1")]),
        response_records=[
            {
                "id": "round-1",
                "answers": {
                    "processing_state": "analyzed",
                    "answers": [{"skipped": False}],
                },
            },
            {
                "id": "round-2",
                "answers": {
                    "processing_state": "failed",
                    "answers": [{"skipped": False}],
                },
            },
            {
                "id": "round-3",
                "answers": {
                    "processing_state": "saved",
                    "answers": [{"skipped": True}],
                },
            },
        ],
    )

    assert result.pending_response_ids == ["round-2"]
    assert not result.analysis_current
    assert not result.eligible_for_final_confirmation


def test_explicit_skip_does_not_resolve_missing_requirement():
    result = build_project_readiness(
        "test-project",
        analysis([requirement("R1", "missing")]),
        response_records=[
            {
                "id": "response-1",
                "answers": {
                    "processing_state": "saved",
                    "answers": [{"skipped": True}],
                },
            }
        ],
    )

    assert result.analysis_current
    assert result.score == 0
    assert result.has_blockers
    assert not result.eligible_for_final_confirmation
