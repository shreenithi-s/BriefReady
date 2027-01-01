from types import SimpleNamespace

from app.services.decision_deduplication import same_decision


def requirement(**changes):
    values = dict(
        id="REQ-007",
        name="Offline Data Synchronization",
        description="Synchronization of offline inspection records.",
        status="missing",
        applicability="undetermined",
        source="ai_discovery",
        clarification_question=(
            "How should offline records be synchronized?"
        ),
    )
    values.update(changes)
    return SimpleNamespace(**values)


def placeholder(**changes):
    question = "How should offline records be synchronized?"
    values = dict(
        id="DOMAIN-example",
        name=question,
        description=(
            "A domain-specific decision requiring client clarification."
        ),
        clarification_question=question,
    )
    values.update(changes)
    return requirement(**values)


def test_domain_placeholder_matches_existing_decision():
    assert same_decision(requirement(), placeholder())


def test_domain_placeholder_matches_in_reverse_order():
    assert same_decision(placeholder(), requirement())


def test_distinct_questions_are_not_merged():
    assert not same_decision(
        requirement(),
        placeholder(
            clarification_question="Who approves offline records?"
        ),
    )


def test_confirmed_intent_is_not_merged():
    assert not same_decision(
        requirement(status="confirmed"),
        placeholder(),
    )


def test_different_applicability_is_not_merged():
    assert not same_decision(
        requirement(applicability="required"),
        placeholder(),
    )
