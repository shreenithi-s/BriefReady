from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project import Project
from app.blueprint_schemas import (
    BlueprintRequest,
    BlueprintRecord,
    BlueprintStatus,
)
from app.routes.confirmation import load_confirmation_context
from app.services.blueprint_service import (
    BlueprintError,
    build_confirmed_scope,
    generate_blueprint,
    validate_blueprint,
)


router = APIRouter(
    prefix="/api/projects",
    tags=["Execution Blueprint"],
)

GENERATION_LEASE = timedelta(minutes=10)


def storage_dict(project):
    if isinstance(project.blueprint, dict):
        return dict(project.blueprint)

    return {}


def generation_is_active(storage, revision):
    generation = storage.get("generation")

    if not isinstance(generation, dict):
        return False

    if generation.get("revision") != revision:
        return False

    try:
        started = datetime.fromisoformat(
            generation["started_at"]
        )

        age = datetime.now(timezone.utc) - started

        return timedelta(0) <= age < GENERATION_LEASE

    except (KeyError, TypeError, ValueError):
        return False


def current_blueprint(project, analysis, confirmation):
    if not confirmation.blueprint_unlocked:
        return None

    raw = storage_dict(project).get("blueprint")

    if raw is None:
        return None

    try:
        record = BlueprintRecord.model_validate(raw)

        if record.revision != confirmation.revision:
            return None

        scope = build_confirmed_scope(analysis)

        if record.confirmed_scope != scope:
            return None

        validate_blueprint(record.plan, scope)

        return record

    except (ValidationError, BlueprintError):
        return None


def build_blueprint_status(project, analysis, confirmation):
    storage = storage_dict(project)

    record = current_blueprint(
        project,
        analysis,
        confirmation,
    )

    if record is not None:
        state = "generated"

    elif not confirmation.blueprint_unlocked:
        state = (
            "stale"
            if storage.get("blueprint") is not None
            else "locked"
        )

    elif generation_is_active(
        storage,
        confirmation.revision,
    ):
        state = "generating"

    elif storage.get("blueprint") is not None:
        state = "stale"

    else:
        state = "not_generated"

    return BlueprintStatus(
        project_id=project.id,
        revision=confirmation.revision,
        confirmation_state=confirmation.confirmation_state,
        blueprint_unlocked=confirmation.blueprint_unlocked,
        state=state,
        blocker_reasons=confirmation.blocker_reasons,
        blueprint=record,
    )


def release_generation(db, project_id, token):
    db.rollback()

    db.connection().exec_driver_sql("BEGIN IMMEDIATE")

    project = db.get(
        Project,
        project_id,
        populate_existing=True,
    )

    if project is not None:
        storage = storage_dict(project)
        generation = storage.get("generation") or {}

        if generation.get("token") == token:
            storage.pop("generation", None)
            project.blueprint = storage

    db.commit()


@router.get(
    "/{project_id}/blueprint",
    response_model=BlueprintStatus,
)
def get_blueprint(
    project_id: str,
    db: Session = Depends(get_db),
):
    db.connection().exec_driver_sql("BEGIN")

    project, analysis, records, confirmation = (
        load_confirmation_context(db, project_id)
    )

    return build_blueprint_status(
        project,
        analysis,
        confirmation,
    )


@router.post(
    "/{project_id}/blueprint",
    response_model=BlueprintStatus,
)
def create_blueprint(
    project_id: str,
    payload: BlueprintRequest,
    db: Session = Depends(get_db),
):
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")

    project, analysis, records, confirmation = (
        load_confirmation_context(db, project_id)
    )

    if payload.revision != confirmation.revision:
        raise HTTPException(
            status_code=409,
            detail="Requirement revision has changed",
        )

    if not confirmation.blueprint_unlocked:
        raise HTTPException(
            status_code=409,
            detail="Current requirements need final confirmation",
        )

    existing = current_blueprint(
        project,
        analysis,
        confirmation,
    )

    if existing is not None:
        return build_blueprint_status(
            project,
            analysis,
            confirmation,
        )

    storage = storage_dict(project)

    if generation_is_active(storage, payload.revision):
        raise HTTPException(
            status_code=409,
            detail="Blueprint generation is already in progress",
        )

    try:
        scope = build_confirmed_scope(analysis)
    except BlueprintError:
        raise HTTPException(
            status_code=409,
            detail="Confirmed scope is invalid",
        )

    project_type = analysis.project_type
    domain = analysis.domain
    token = str(uuid4())

    storage["generation"] = {
        "token": token,
        "revision": payload.revision,
        "started_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    project.blueprint = storage

    db.commit()

    # No database write lock is held during the AI request.
    try:
        plan = generate_blueprint(
            project_type,
            domain,
            scope,
        )

        validate_blueprint(plan, scope)

    except Exception as exc:
        release_generation(db, project_id, token)

        raise HTTPException(
            status_code=503,
            detail="Blueprint generation unavailable",
        ) from exc

    db.connection().exec_driver_sql("BEGIN IMMEDIATE")

    try:
        project, analysis, records, confirmation = (
            load_confirmation_context(db, project_id)
        )
    except HTTPException:
        release_generation(db, project_id, token)
        raise

    storage = storage_dict(project)
    generation = storage.get("generation") or {}

    if (
        confirmation.revision != payload.revision
        or not confirmation.blueprint_unlocked
        or generation.get("token") != token
    ):
        release_generation(db, project_id, token)

        raise HTTPException(
            status_code=409,
            detail="Requirements changed during generation",
        )

    record = BlueprintRecord(
        revision=payload.revision,
        generated_at=datetime.now(
            timezone.utc
        ).isoformat(),
        confirmed_scope=scope,
        plan=plan,
    )

    storage["blueprint"] = record.model_dump(
        mode="json"
    )

    storage.pop("generation", None)

    project.blueprint = storage

    result = build_blueprint_status(
        project,
        analysis,
        confirmation,
    )

    db.commit()

    return result
