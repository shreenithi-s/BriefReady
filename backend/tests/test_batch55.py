from app.analysis_schemas import ProjectAnalysis, Requirement
from app.services.decision_deduplication import canonicalize_decisions
from app.services.clarification_service import build_clarification_form
from app.services.readiness_service import calculate_weighted_score


def requirement(identity, **changes):
    data = {
        "id": identity,
        "category": "Timeline",
        "name": "Exhibition deadline",
        "description": "Determine exhibition completion date",
        "status": "missing",
        "applicability": "required",
        "source": "ai_discovery",
        "importance": "medium",
        "evidence": [],
        "clarification_question": "What is the exhibition deadline?",
    }
    data.update(changes)
    return Requirement(**data)


def analysis(items, **changes):
    data = {
        "project_type": "Museum monitoring platform",
        "domain": "Cultural heritage",
        "summary": "Museum conservation and monitoring",
        "domain_uncertainties": [],
        "requirements": items,
        "deliverables": [],
    }
    data.update(changes)
    return ProjectAnalysis(**data)


def test_duplicate_across_categories_and_statuses():
    first = requirement("R1")
    second = requirement(
        "R2",
        category="Delivery",
        status="unclear",
        importance="high",
        evidence=["before the exhibition"],
    )

    result = canonicalize_decisions(analysis([first, second]))

    assert len(result.requirements) == 1
    assert result.requirement_aliases == {"R2": "R1"}
    assert result.requirements[0].status == "unclear"
    assert result.requirements[0].importance == "high"
    assert result.requirements[0].evidence == ["before the exhibition"]

    score = calculate_weighted_score(result.requirements)
    assert score.scored_requirements == 1
    assert score.possible_weight == 3


def test_confirmed_intent_and_feasibility_remain_separate():
    offline = requirement(
        "R1",
        name="Offline operation",
        description="Support offline monitoring",
        status="confirmed",
        evidence=["must work offline"],
        source="client_request",
        clarification_question=None,
    )

    alerts = requirement(
        "R2",
        name="Real-time alerts",
        description="Send immediate alerts",
        status="confirmed",
        evidence=["real-time alerts"],
        source="client_request",
        clarification_question=None,
    )

    feasibility = requirement(
        "R3",
        name="Offline alert delivery",
        description="Determine alert delivery without connectivity",
        status="unclear",
        evidence=["must work offline", "real-time alerts"],
        clarification_question="How should staff receive alerts without internet access?",
        importance="high",
    )

    result = canonicalize_decisions(
        analysis([offline, alerts, feasibility])
    )

    assert len(result.requirements) == 3
    assert len(build_clarification_form("P1", result).questions) == 1
    assert calculate_weighted_score(result.requirements).score < 100


def test_distinct_decisions_are_not_merged():
    first = requirement("R1")
    second = requirement(
        "R2",
        name="Exhibition opening date",
        description="Determine public opening date",
        clarification_question="When does the exhibition open?",
    )

    result = canonicalize_decisions(analysis([first, second]))
    assert len(result.requirements) == 2


def test_niche_questions_are_not_truncated():
    decisions = [
        ("Environmental thresholds", "What temperature limits apply to each artefact?"),
        ("Historical data", "What historical readings are available?"),
        ("Languages", "Which languages must staff interfaces support?"),
        ("Inventory integration", "Which inventory system is currently used?"),
        ("Photo retention", "How long may artefact photographs be retained?"),
        ("Offline alerts", "How should alerts reach staff without internet?"),
        ("Data residency", "Which data may leave museum infrastructure?"),
        ("Acceptance", "How will monitoring accuracy be evaluated?"),
    ]

    items = [
        requirement(
            f"R{index}",
            name=name,
            description=name,
            clarification_question=question,
            applicability="undetermined",
        )
        for index, (name, question) in enumerate(decisions)
    ]

    result = canonicalize_decisions(analysis(items))
    form = build_clarification_form("P1", result)

    assert len(form.questions) == 8
    assert all(item.applicability == "undetermined" for item in result.requirements)


def test_question_priority_order():
    items = [
        requirement(
            f"R{index}",
            name=priority,
            description=priority,
            clarification_question=f"Clarify {priority} decision?",
            importance=priority,
        )
        for index, priority in enumerate(["low", "medium", "high"])
    ]

    form = build_clarification_form("P1", analysis(items))
    assert [question.priority for question in form.questions] == [
        "high", "medium", "low"
    ]


def test_aliases_survive_repeated_canonicalization():
    result = canonicalize_decisions(
        analysis([requirement("R1"), requirement("R2")])
    )

    repeated = canonicalize_decisions(result)
    assert repeated.model_dump() == result.model_dump()


def test_different_applicability_is_not_silently_merged():
    result = canonicalize_decisions(analysis([
        requirement("R1", applicability="required"),
        requirement("R2", applicability="optional"),
    ]))

    assert len(result.requirements) == 2
