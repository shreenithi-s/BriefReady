import hashlib
import json
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis_schemas import ProjectAnalysis
from app.clarification_schemas import (
    AnalysisResult, ClarificationForm, ResponseHistory, ResponseRecord,
    ResponseSubmission, ResponseSubmissionResult,
)
from app.auth import require_owner
from app.database import get_db
from app.project_access import require_owned_project
from app.protection import ai_admission
from app.models.project import ClientResponse
from app.services.clarification_service import build_clarification_form, validate_answer
from app.services.iterative_analysis import reanalyze

router = APIRouter(prefix="/api/projects", tags=["Clarifications"])


def _analysis(project):
    if project.analysis is None:
        raise HTTPException(status_code=409, detail="Project must be analyzed first")
    try:
        return ProjectAnalysis.model_validate(project.analysis)
    except ValidationError as exc:
        raise HTTPException(status_code=500, detail="Stored project analysis is invalid") from exc


def _records(db, project_id):
    stmt = select(ClientResponse).where(ClientResponse.project_id == project_id).order_by(
        ClientResponse.round_number, ClientResponse.created_at, ClientResponse.id)
    return list(db.scalars(stmt.execution_options(populate_existing=True)).all())


def _history(records):
    return [{"response_id": row.id, "round_number": row.round_number,
             "created_at": row.created_at.isoformat(), **row.answers} for row in records]


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _stored_analysis_hash(project):
    return _hash(ProjectAnalysis.model_validate(project.analysis).model_dump(mode="json"))


def _answer_conflicts(records, current_answers, current_response_id):
    prior = []
    superseded = set()
    for record in records:
        for answer in record.answers.get("answers", []):
            if answer.get("skipped"):
                continue
            prior.append((record.id, answer))
            if answer.get("correction_of"):
                superseded.add(answer["correction_of"])
    conflicts = set()
    for current in current_answers:
        if current.get("skipped"):
            continue
        for prior_id, earlier in prior:
            if prior_id in superseded:
                continue
            if earlier.get("question_id") != current.get("question_id"):
                continue
            if earlier.get("value") == current.get("value") and earlier.get("not_applicable") == current.get("not_applicable"):
                continue
            if current.get("correction_of") == prior_id:
                continue
            conflicts.update(current.get("requirement_ids", []))
    return conflicts


def _preserve_history_conflicts(updated, history):
    active = {}

    for record in history:
        response_id = record["response_id"]

        for answer in record.get("answers", []):
            if answer.get("skipped"):
                continue

            question_id = answer.get("question_id")
            entries = active.setdefault(question_id, [])
            correction = answer.get("correction_of")

            if correction:
                entries[:] = [
                    entry for entry in entries
                    if entry[0] != correction
                ]

            entries.append((response_id, answer))

    conflicts = set()

    for entries in active.values():
        values = {
            _hash({
                "value": answer.get("value"),
                "not_applicable": answer.get("not_applicable", False),
            })
            for _, answer in entries
        }

        if len(values) > 1:
            for _, answer in entries:
                conflicts.update(answer.get("requirement_ids", []))

    conflicts = {
        updated.requirement_aliases.get(item_id, item_id)
        for item_id in conflicts
    }

    requirements = []

    for item in updated.requirements:
        if item.id in conflicts:
            data = item.model_dump()
            data["status"] = "conflicting"

            if data["applicability"] == "not_applicable":
                data["applicability"] = "undetermined"

            data["clarification_question"] = (
                "The client responses conflict. Which answer should be used?"
            )
            item = type(item).model_validate(data)

        requirements.append(item)

    missing = conflicts - {item.id for item in requirements}

    if missing:
        raise ValueError("Conflicting requirements missing from analysis")

    return updated.model_copy(update={"requirements": requirements})


@router.get("/{project_id}/clarifications", response_model=ClarificationForm)
def get_clarifications(
    project_id: str,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    db.connection().exec_driver_sql("BEGIN")
    project = require_owned_project(db, project_id, owner_id)
    analysis = _analysis(project)
    state = [{"id": row.id, "round": row.round_number, "answers": row.answers}
             for row in _records(db, project_id)]
    return build_clarification_form(project_id, analysis, state)


@router.get("/{project_id}/responses", response_model=ResponseHistory)
def get_response_history(
    project_id: str,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    db.connection().exec_driver_sql("BEGIN")
    require_owned_project(db, project_id, owner_id)
    return ResponseHistory(project_id=project_id, responses=[
        ResponseRecord(id=row.id, project_id=row.project_id, round_number=row.round_number,
                       answers=row.answers, created_at=row.created_at)
        for row in _records(db, project_id)])


@router.post("/{project_id}/responses", response_model=ResponseSubmissionResult, status_code=202)
def submit_responses(
    project_id: str, payload: ResponseSubmission,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
    admit=Depends(ai_admission),
):
    # SQLite write lock serializes idempotency check + insert across workers.
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    project = require_owned_project(db, project_id, owner_id)
    analysis = _analysis(project)
    records = _records(db, project_id)
    duplicate = next((row for row in records if row.answers.get("idempotency_key") == payload.idempotency_key), None)
    if duplicate:
        if duplicate.answers.get("request_hash") != _hash(payload.model_dump(mode="json")):
            db.rollback()
            raise HTTPException(status_code=409, detail="Idempotency key was already used for different content")
        db.commit()
        return ResponseSubmissionResult(response_id=duplicate.id, round_number=duplicate.round_number,
            processing_state=duplicate.answers.get("processing_state", "saved"), duplicate=True,
            # This request only returns the prior result; it does not update analysis.
            analysis_updated=False,
            detail="This submission was already received.")
    state = [{"id": row.id, "round": row.round_number, "answers": row.answers} for row in records]
    form = build_clarification_form(project_id, analysis, state)
    if payload.form_revision != form.revision:
        db.rollback()
        raise HTTPException(status_code=409, detail="Clarification form is stale; fetch the current form")
    if not payload.answers:
        db.rollback()
        raise HTTPException(status_code=422, detail="At least one answer or explicit skip is required")
    question_map = {question.id: question for question in form.questions}
    saved_answers = []
    for answer in payload.answers:
        question = question_map.get(answer.question_id)
        if question is None:
            db.rollback()
            raise HTTPException(status_code=422, detail="Unknown or inactive question ID")
        if answer.skipped:
            if answer.value is not None or answer.not_applicable:
                db.rollback()
                raise HTTPException(status_code=422, detail="Skipped answer cannot include a value")
        else:
            try:
                validate_answer(question, answer.value, answer.not_applicable)
            except ValueError as exc:
                db.rollback()
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        if answer.correction_of:
            target = next((row for row in records if row.id == answer.correction_of), None)
            if target is None or not any(
                prior.get("question_id") == answer.question_id
                for prior in target.answers.get("answers", [])
            ):
                db.rollback()
                raise HTTPException(status_code=422, detail="Correction target did not answer this question")
        saved_answers.append({
            "question_id": answer.question_id, "requirement_ids": question.requirement_ids,
            "question_snapshot": question.model_dump(mode="json"), "value": answer.value,
            "skipped": answer.skipped, "not_applicable": answer.not_applicable,
            "correction_of": answer.correction_of,
        })
    analyze = not all(item["skipped"] for item in saved_answers)
    if analyze:
        admit(owner_id, project_id, "reanalysis")
    round_number = max((row.round_number for row in records), default=0) + 1
    row = ClientResponse(id=str(uuid4()), project_id=project_id, round_number=round_number,
        answers={"idempotency_key": payload.idempotency_key, "form_revision": payload.form_revision,
                 "request_hash": _hash(payload.model_dump(mode="json")),
                 "processing_state": "processing" if analyze else "saved", "answers": saved_answers})
    db.add(row)
    project.blueprint = None
    db.commit()
    response_id = row.id
    if not analyze:
        return ResponseSubmissionResult(response_id=response_id, round_number=round_number,
            processing_state="saved", analysis_updated=False, detail="Explicit skips were recorded.")

    analysis_snapshot = analysis.model_dump(mode="json")
    analysis_hash = _hash(analysis_snapshot)
    db.connection().exec_driver_sql("BEGIN")
    project = require_owned_project(db, project_id, owner_id)
    history_snapshot = _history(_records(db, project_id))
    original_request = project.original_request
    db.rollback()
    try:
        updated = reanalyze(original_request, analysis, history_snapshot)
        updated = _preserve_history_conflicts(updated, history_snapshot)
    except Exception:
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        require_owned_project(db, project_id, owner_id)
        row = db.get(ClientResponse, response_id)
        row.answers = {**row.answers, "processing_state": "failed"}
        db.commit()
        return ResponseSubmissionResult(response_id=response_id, round_number=round_number,
            processing_state="failed", analysis_updated=False,
            detail="Answers were saved; analysis failed and can be retried.")

    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    project = require_owned_project(db, project_id, owner_id)
    if _stored_analysis_hash(project) != analysis_hash or _history(_records(db, project_id)) != history_snapshot:
        row = db.get(ClientResponse, response_id)
        row.answers = {**row.answers, "processing_state": "saved"}
        db.commit()
        return ResponseSubmissionResult(response_id=response_id, round_number=round_number,
            processing_state="saved", analysis_updated=False,
            detail="Answers are saved; concurrent changes require reanalysis.")
    project.analysis = updated.model_dump(mode="json")
    project.status = "analyzed"
    project.blueprint = None
    row = db.get(ClientResponse, response_id)
    row.answers = {**row.answers, "processing_state": "analyzed"}
    db.commit()
    return ResponseSubmissionResult(response_id=response_id, round_number=round_number,
        processing_state="analyzed", analysis_updated=True, detail="Answers were analyzed.")


@router.post("/{project_id}/reanalyze", response_model=AnalysisResult, status_code=202)
def retry_reanalysis(
    project_id: str,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
    admit=Depends(ai_admission),
):
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    project = require_owned_project(db, project_id, owner_id)
    analysis = _analysis(project)
    records = _records(db, project_id)
    if not records:
        db.rollback()
        raise HTTPException(status_code=409, detail="No saved responses to reanalyze")
    if not any(
        record.answers.get("processing_state") != "analyzed"
        and any(not answer.get("skipped") for answer in record.answers.get("answers", []))
        for record in records
    ):
        return AnalysisResult(project_id=project_id, processing_state="analyzed", analysis=project.analysis)
    admit(owner_id, project_id, "reanalysis")
    db.commit()
    project_id_value = project.id
    original_request = project.original_request
    snapshot_hash = _hash(analysis.model_dump(mode="json"))
    history = _history(records)
    try:
        updated = reanalyze(original_request, analysis, history)
        updated = _preserve_history_conflicts(updated, history)
    except Exception:
        project = require_owned_project(db, project_id, owner_id)
        return AnalysisResult(project_id=project_id_value, processing_state="failed",
                              analysis=project.analysis)
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    project = require_owned_project(db, project_id, owner_id)
    if _stored_analysis_hash(project) != snapshot_hash or _history(_records(db, project_id)) != history:
        db.rollback()
        raise HTTPException(status_code=409, detail="Project changed during reanalysis; retry with current state")
    project.analysis = updated.model_dump(mode="json")
    project.status = "analyzed"
    project.blueprint = None
    for record in records:
        record.answers = {**record.answers, "processing_state": "analyzed"}
    db.commit()
    return AnalysisResult(project_id=project_id_value, processing_state="analyzed", analysis=project.analysis)
