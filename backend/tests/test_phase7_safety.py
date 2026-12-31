from app.analysis_schemas import ProjectAnalysis
from app.routes.clarifications import _preserve_history_conflicts


def make_analysis():
    return ProjectAnalysis.model_validate({
        "project_type": "software",
        "domain": "general",
        "summary": "A software project",
        "domain_uncertainties": [],
        "deliverables": [],
        "requirements": [{
            "id": "REQ-001",
            "category": "Functionality",
            "name": "Export format",
            "description": "Export data as JSON",
            "status": "confirmed",
            "applicability": "required",
            "source": "client_request",
            "importance": "high",
            "evidence": ["Export data as JSON"],
            "clarification_question": None,
        }],
    })


def record(response_id, value, correction=None, skipped=False):
    return {
        "response_id": response_id,
        "answers": [{
            "question_id": "Q-001",
            "requirement_ids": ["REQ-001"],
            "value": value,
            "skipped": skipped,
            "not_applicable": False,
            "correction_of": correction,
        }],
    }


def test_history_conflict_cannot_be_silently_confirmed():
    analysis = make_analysis()

    result = _preserve_history_conflicts(
        analysis,
        [record("R1", "JSON"), record("R2", "CSV")],
    )

    assert result.requirements[0].status == "conflicting"
    assert result.requirements[0].clarification_question


def test_explicit_correction_resolves_history_conflict():
    analysis = make_analysis()

    result = _preserve_history_conflicts(
        analysis,
        [
            record("R1", "CSV"),
            record("R2", "JSON", correction="R1"),
        ],
    )

    assert result.requirements[0].status == "confirmed"


def test_identical_answers_do_not_create_conflict():
    result = _preserve_history_conflicts(
        make_analysis(),
        [record("R1", "JSON"), record("R2", "JSON")],
    )

    assert result.requirements[0].status == "confirmed"


def test_skipped_answer_does_not_create_conflict():
    result = _preserve_history_conflicts(
        make_analysis(),
        [record("R1", "JSON"), record("R2", None, skipped=True)],
    )

    assert result.requirements[0].status == "confirmed"


def test_conflict_check_preserves_original_analysis():
    analysis = make_analysis()

    _preserve_history_conflicts(
        analysis,
        [record("R1", "JSON"), record("R2", "CSV")],
    )

    assert analysis.requirements[0].status == "confirmed"
