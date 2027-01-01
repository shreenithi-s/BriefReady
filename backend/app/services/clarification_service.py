import hashlib
import json
import re
from datetime import date

from app.analysis_schemas import ProjectAnalysis, Requirement
from app.clarification_schemas import ClarificationForm, ClarificationQuestion


def form_revision(analysis: ProjectAnalysis, response_state: list[dict]) -> str:
    payload = {
        "analysis": analysis.model_dump(mode="json"),
        "response_state": response_state,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(b"clarification-form-v2:" + raw).hexdigest()


def _question_id(requirement_ids: list[str]) -> str:
    raw = "|".join(sorted(requirement_ids)).encode("utf-8")
    return "Q-" + hashlib.sha256(raw).hexdigest()[:16]


def _input_type(item: Requirement) -> str:
    question = (item.clarification_question or "").strip().lower()

    if len(question) > 180:
        return "long_text"

    if re.search(
        r"\b(or|and|range|timeframe|approximately|flexible|whether)\b",
        question,
    ):
        return "text"

    if re.search(
        r"^(by what date|on what date|what date)\b",
        question,
    ):
        return "date"

    if re.search(
        r"^when\b.*\b(launch|deliver|complete|finish|release)\b",
        question,
    ):
        return "date"

    if re.search(
        r"^(what is|please specify|provide)\b.*\b"
        r"(target date|launch date|delivery date|completion date|deadline)\b",
        question,
    ):
        return "date"

    if re.search(r"^how many\b", question):
        return "number"

    return "text"


def build_clarification_form(project_id: str, analysis: ProjectAnalysis,
                             response_state: list[dict] | None = None) -> ClarificationForm:
    requirements = {item.id: item for item in analysis.requirements}
    grouped: dict[str, set[str]] = {}
    # Only explicit, previously AI-validated groups can combine questions.
    for group in analysis.clarification_groups:
        valid = sorted({item_id for item_id in group if item_id in requirements})
        if len(valid) > 1:
            valid.extend(alias for alias, canonical in analysis.requirement_aliases.items()
                         if canonical in valid and alias not in valid)
            valid.sort()
            group_key = "|".join(valid)
            grouped[group_key] = set(valid)
    assigned = {item_id for members in grouped.values() for item_id in members}
    for item in analysis.requirements:
        if item.id not in assigned:
            aliases = {alias for alias, canonical in analysis.requirement_aliases.items()
                       if canonical == item.id}
            grouped[item.id] = {item.id, *aliases}

    questions = []
    for members in grouped.values():
        items = [requirements[item_id] for item_id in sorted(members) if item_id in requirements]
        unresolved = [item for item in items if item.status != "confirmed" or item.applicability == "undetermined"]
        if not unresolved:
            continue
        text = unresolved[0].clarification_question or f"Could you clarify {unresolved[0].name}?"
        # A grouped prompt is used only when the AI grouping explicitly marked
        # the same underlying decision; every original question remains linked.
        question = ClarificationQuestion(
            id=_question_id(sorted(members)),
            requirement_ids=sorted(members),
            category=unresolved[0].category,
            text=text,
            reason=(f"The analysis marks {unresolved[0].name} as "
                    f"{unresolved[0].status}; the answer will clarify this decision."),
            priority=max((item.importance for item in unresolved), key={"low": 0, "medium": 1, "high": 2}.__getitem__),
            blocking=any(item.applicability in ("required", "undetermined") for item in unresolved),
            input_type=_input_type(unresolved[0]),
            options=[],
            allow_other=False,
        )
        questions.append(question)

    priority_order = {"high": 0, "medium": 1, "low": 2}
    questions.sort(
        key=lambda item: (
            not item.blocking,
            priority_order[item.priority],
            item.id
        )
    )
    return ClarificationForm(
        project_id=project_id,
        revision=form_revision(analysis, response_state or []),
        questions=questions,
    )


def validate_answer(question: ClarificationQuestion, value, not_applicable: bool):
    if not_applicable:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Explain why this requirement does not apply")
        return
    if value is None:
        raise ValueError("An answer value is required")
    kind = question.input_type
    if kind in ("text", "long_text"):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Answer must be non-empty text")
    elif kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Answer must be numeric")
    elif kind == "date":
        if not isinstance(value, str):
            raise ValueError("Answer must be an ISO date")
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("Answer must be an ISO date") from exc
    elif kind == "yes_no":
        if not isinstance(value, bool):
            raise ValueError("Answer must be yes or no")
    elif kind == "single_choice":
        if not isinstance(value, str) or (value not in question.options and not question.allow_other):
            raise ValueError("Answer must be one of the suggested choices or free text")
    elif kind == "multiple_choice":
        if not isinstance(value, list) or not value or any(not isinstance(item, str) for item in value):
            raise ValueError("Answer must be a non-empty list of choices")
        if not question.allow_other and any(item not in question.options for item in value):
            raise ValueError("Answer contains an unsupported choice")
