import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date

from pydantic import ValidationError

from app.analysis_schemas import ProjectAnalysis, Requirement
from app.blueprint_schemas import BlueprintRecord
from app.brief_schemas import (
    BRIEF_STORAGE_PREFIX,
    BriefBlueprintSummary,
    BriefClarificationAnswer,
    BriefClarificationResponse,
    BriefEntry,
    BriefRead,
    BriefReadiness,
    BriefRequirementGroups,
    BriefSnapshot,
    BriefStorage,
    GeneratedStatus,
    is_structured_brief,
)
from app.confirmation_schemas import ConfirmationStatus
from app.models.project import Project
from app.services.blueprint_service import build_confirmed_scope
from app.services.clarification_service import build_clarification_form
from app.services.readiness_service import build_project_readiness
from app.services.uncertainty_radar import build_uncertainty_radar


# Section labels only. Requirements of every category remain in the brief.
SECTION_LABELS = {
    "objectives": {"objective", "objectives", "project objective", "project objectives", "project goal"},
    "deliverables": {"deliverable", "deliverables", "expected deliverables", "project deliverables"},
    "constraints": {"constraint", "constraints", "client constraints", "project constraints",
                    "technical constraints", "budget constraints", "timeline constraints"},
    "budget": {"budget", "project budget", "budget constraints"},
    "timeline": {"timeline", "project timeline", "timeline constraints", "schedule",
                 "deadline", "delivery deadline", "launch date", "delivery date"},
    "definition_of_done": {"definition of done", "done criteria"},
    "acceptance_criteria": {"acceptance criteria", "acceptance criterion", "success criteria"},
}
CURRENCY = r"(?:₹|\$|€|£|INR|USD|EUR|GBP)"
AMOUNT = r"(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d{1,2})?"
BUDGET_STATEMENT = re.compile(
    rf"(?:project )?budget\s*(?::|\bis\b|=)\s*(?:{CURRENCY}\s*{AMOUNT}|{AMOUNT}\s*{CURRENCY})\.?",
    re.IGNORECASE,
)
TIMELINE_STATEMENT = re.compile(
    r"(?:project timeline|timeline|deadline|delivery deadline|launch date|delivery date)"
    r"\s*(?::|\bis\b|=)\s*(?:(\d{4}-\d{2}-\d{2})|[1-9]\d*\s+(?:days?|weeks?|months?|years?))\.?",
    re.IGNORECASE,
)
TENTATIVE_CONTEXT = re.compile(
    r"\?|\b(?:maybe|tentative|provisional|estimate[ds]?|draft|consider(?:ing)?|"
    r"alternatives?|examples?|unless|if|to be confirmed|tbd)\b",
    re.IGNORECASE,
)
PROCESSING_STATES = {"saved", "processing", "analyzed", "failed"}


class InvalidBriefStorage(ValueError):
    pass


@dataclass(frozen=True)
class BriefSource:
    revision: str
    generated_as: GeneratedStatus
    snapshot: BriefSnapshot


def _fingerprint(value) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def read_brief(project: Project, source: BriefSource | None) -> BriefRead:
    raw = project.brief
    revision = source.revision if source else None
    if raw is None:
        return BriefRead(
            project_id=project.id, status="not_generated", current_source_revision=revision,
            edit_revision=None,
        )
    if not is_structured_brief(raw):
        return BriefRead(
            project_id=project.id, status="legacy", current_source_revision=revision,
            edit_revision=_fingerprint({"legacy_text": raw}), legacy_text=raw,
        )

    if not raw.startswith(BRIEF_STORAGE_PREFIX):
        raise InvalidBriefStorage
    try:
        stored = BriefStorage.model_validate_json(raw[len(BRIEF_STORAGE_PREFIX):])
    except ValidationError as exc:
        raise InvalidBriefStorage from exc
    document = stored.document
    if source and document.source_revision == revision:
        if document.snapshot != source.snapshot or document.generated_as != source.generated_as:
            raise InvalidBriefStorage
    return BriefRead(
        project_id=project.id,
        status=document.generated_as if document.source_revision == revision else "stale",
        current_source_revision=revision,
        edit_revision=document.edit_revision,
        brief=document,
        legacy_text=stored.legacy_text,
    )


def serialize_brief(stored: BriefStorage) -> str:
    return BRIEF_STORAGE_PREFIX + stored.model_dump_json()


def _response_history(records: list[dict], pending_ids: list[str]) -> list[BriefClarificationResponse]:
    history = []
    for record in records:
        payload = record["answers"]
        state = payload.get("processing_state")
        answers = []
        for item in payload.get("answers", []):
            question = item.get("question_snapshot") or {}
            # Older records may only retain the question ID.
            question_id = item.get("question_id")
            if not question_id:
                continue
            answers.append(BriefClarificationAnswer(
                question_id=question_id,
                question_text=question.get("text"),
                requirement_ids=item.get("requirement_ids", []),
                value=item.get("value"),
                skipped=item.get("skipped", False),
                not_applicable=item.get("not_applicable", False),
                correction_of=item.get("correction_of"),
            ))
        history.append(BriefClarificationResponse(
            response_id=record["id"], round_number=record["round_number"],
            processing_state=state if state in PROCESSING_STATES else "unknown",
            pending_analysis=record["id"] in pending_ids, answers=answers,
        ))
    return history


def _client_evidence(original_request: str, history: list[BriefClarificationResponse]) -> list[str]:
    analyzed = [
        (record.response_id, answer)
        for record in history if record.processing_state == "analyzed"
        for answer in record.answers if not answer.skipped
    ]
    corrected = {(answer.correction_of, answer.question_id) for _, answer in analyzed}
    texts = [original_request]
    for response_id, answer in analyzed:
        if (response_id, answer.question_id) in corrected or answer.value is None:
            continue
        values = answer.value if isinstance(answer.value, list) else [answer.value]
        texts.extend(str(value) for value in values)
    return texts


def _explicit_decision(quote: str, section: str, client_texts: list[str]) -> bool:
    if section not in ("budget", "timeline"):
        return True
    line = quote.strip()
    if not any(
        not TENTATIVE_CONTEXT.search(text) and line in (part.strip() for part in text.splitlines())
        for text in client_texts
    ):
        return False
    if section == "budget":
        return BUDGET_STATEMENT.fullmatch(line) is not None
    match = TIMELINE_STATEMENT.fullmatch(line)
    if not match:
        return False
    if match[1] is not None:
        try:
            date.fromisoformat(match[1])
        except ValueError:
            return False
    return True


def _client_sections(requirements: list[Requirement], client_texts: list[str]) -> dict[str, list[BriefEntry]]:
    sections: dict[str, list[BriefEntry]] = {name: [] for name in SECTION_LABELS}
    for requirement in requirements:
        if requirement.applicability not in ("required", "optional"):
            continue
        labels = {requirement.category.strip().casefold(), requirement.name.strip().casefold()}
        evidence = [
            quote for quote in dict.fromkeys(requirement.evidence)
            if quote.strip() and any(quote in text for text in client_texts)
        ]
        for section, accepted_labels in SECTION_LABELS.items():
            if labels.isdisjoint(accepted_labels):
                continue
            sections[section].extend(
                BriefEntry(
                    text=quote, provenance="client_evidence",
                    requirement_ids=[requirement.id], evidence=[quote],
                )
                for quote in evidence if _explicit_decision(quote, section, client_texts)
            )
    return sections


def _blueprint_summary(record: BlueprintRecord) -> BriefBlueprintSummary:
    plan = record.plan
    return BriefBlueprintSummary(
        revision=record.revision, generated_at=record.generated_at,
        objective=plan.objective, implementation_strategy=plan.implementation_strategy,
        milestones=[milestone.title for milestone in plan.milestones],
        deliverables=[
            BriefEntry(text=item.title, provenance="blueprint_plan", requirement_ids=item.requirement_ids)
            for item in plan.deliverables
        ],
        task_count=len(plan.tasks),
    )


def build_brief_source(
    project: Project,
    analysis: ProjectAnalysis,
    records: list[dict],
    confirmation: ConfirmationStatus,
    blueprint: BlueprintRecord | None,
) -> BriefSource:
    readiness = build_project_readiness(project.id, analysis, records)
    radar = build_uncertainty_radar(project.id, analysis)
    questions = build_clarification_form(project.id, analysis)
    confirmed = confirmation.blueprint_unlocked
    if not readiness.analysis_current:
        readiness_status = "analysis_outdated"
    elif confirmed:
        readiness_status = "scope_confirmed"
    elif readiness.eligible_for_final_confirmation:
        readiness_status = "ready_for_confirmation"
    else:
        readiness_status = "needs_clarification"

    history = _response_history(records, readiness.pending_response_ids)
    client_texts = _client_evidence(project.original_request, history)
    pending_requirement_ids = {
        analysis.requirement_aliases.get(requirement_id, requirement_id)
        for record in history if record.pending_analysis
        for answer in record.answers if not answer.skipped
        for requirement_id in answer.requirement_ids
    }
    # Keep the recorded classification for traceability while withholding entries
    # affected by pending responses from the brief's confirmed commitments.
    pending_review = [
        item for item in radar.groups.confirmed
        if not readiness.analysis_current and (
            item.id in pending_requirement_ids
            or not any(quote and quote in text for quote in item.evidence for text in client_texts)
        )
    ]
    pending_review_ids = {item.id for item in pending_review}
    confirmed_requirements = [item for item in radar.groups.confirmed if item.id not in pending_review_ids]
    groups = BriefRequirementGroups(
        confirmed=confirmed_requirements, unclear=radar.groups.unclear,
        missing=radar.groups.missing, conflicting=radar.groups.conflicting,
        pending_review=pending_review,
    )
    sections = _client_sections(confirmed_requirements, client_texts)
    deliverables = sections["deliverables"]
    acceptance_criteria = sections["acceptance_criteria"]
    seen_deliverables = {item.text.strip().casefold() for item in deliverables}
    for text in analysis.deliverables:
        key = text.strip().casefold()
        if key and key not in seen_deliverables:
            deliverables.append(BriefEntry(text=text, provenance="analysis_candidate"))
            seen_deliverables.add(key)

    summary = _blueprint_summary(blueprint) if blueprint else None
    if blueprint and summary:
        deliverables.extend(summary.deliverables)
        acceptance_criteria.extend(
            BriefEntry(
                text=criterion, provenance="blueprint_plan", requirement_ids=deliverable.requirement_ids,
            )
            for deliverable in blueprint.plan.deliverables
            for criterion in deliverable.acceptance_criteria
        )

    confirmed_scope = build_confirmed_scope(analysis) if confirmed else None
    snapshot = BriefSnapshot(
        title=project.title, original_request=project.original_request,
        project_type=analysis.project_type, domain=analysis.domain, analysis_overview=analysis.summary,
        requirements=groups, domain_uncertainties=radar.domain_uncertainties,
        outstanding_questions=questions.questions,
        readiness=BriefReadiness(
            score=readiness.score, scoring_version=readiness.scoring_version,
            earned_weight=readiness.earned_weight, possible_weight=readiness.possible_weight,
            status=readiness_status, analysis_current=readiness.analysis_current,
            pending_response_ids=readiness.pending_response_ids,
            blocker_reasons=readiness.blocker_reasons,
        ),
        confirmation_state=confirmation.confirmation_state,
        confirmed_scope=confirmed_scope, blueprint_summary=summary, clarification_responses=history,
        **sections,
    )
    fingerprint = _fingerprint({
        "source_version": 1,
        "project_revision": confirmation.revision,
        "confirmed_at": confirmation.confirmation.confirmed_at if confirmed and confirmation.confirmation else None,
        "snapshot": snapshot.model_dump(mode="json"),
    })
    return BriefSource(fingerprint, "finalized" if confirmed else "draft", snapshot)
