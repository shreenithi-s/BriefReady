from app.transactions import begin_read_snapshot, begin_write_transaction
from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis_schemas import ProjectAnalysis
from app.confirmation_schemas import (
    ConfirmationRequest,
    ConfirmationStatus,
)
from app.auth import require_owner
from app.database import get_db
from app.project_access import require_owned_project
from app.models.project import ClientResponse
from app.services.confirmation_service import (
    build_confirmation_status,
    create_confirmation_storage,
)


router = APIRouter(
    prefix="/api/projects",
    tags=["Confirmation"],
)


def load_confirmation_context(
    db: Session,
    project_id: str,
    owner_id: str,
):
    project = require_owned_project(db, project_id, owner_id)

    if project.analysis is None:
        raise HTTPException(
            status_code=409,
            detail="Project must be analyzed first",
        )

    try:
        analysis = ProjectAnalysis.model_validate(
            project.analysis
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=500,
            detail="Stored project analysis is invalid",
        ) from exc

    statement = (
        select(ClientResponse)
        .where(ClientResponse.project_id == project_id)
        .order_by(
            ClientResponse.round_number,
            ClientResponse.id,
        )
        .execution_options(populate_existing=True)
    )

    records = [
        {
            "id": row.id,
            "round_number": row.round_number,
            "answers": row.answers,
        }
        for row in db.scalars(statement).all()
    ]

    status = build_confirmation_status(
        project_id=project.id,
        original_request=project.original_request,
        analysis=analysis,
        response_records=records,
        storage=project.blueprint,
    )

    return project, analysis, records, status


@router.get(
    "/{project_id}/confirmation",
    response_model=ConfirmationStatus,
)
def get_confirmation(
    project_id: str,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    begin_read_snapshot(db)

    _, _, _, status = load_confirmation_context(
        db,
        project_id,
        owner_id,
    )

    return status


@router.post(
    "/{project_id}/confirmation",
    response_model=ConfirmationStatus,
)
def confirm_project(
    project_id: str,
    payload: ConfirmationRequest,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    begin_write_transaction(db)

    project, analysis, records, status = (
        load_confirmation_context(db, project_id, owner_id)
    )

    if payload.revision != status.revision:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Confirmation revision is stale; review current requirements",
        )

    if not status.eligible_for_final_confirmation:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Project has unresolved requirements",
                "blocker_reasons": status.blocker_reasons,
            },
        )

    if status.confirmation_state == "confirmed":
        db.commit()
        return status

    project.blueprint = create_confirmation_storage(
        status.revision
    )

    result = build_confirmation_status(
        project_id=project.id,
        original_request=project.original_request,
        analysis=analysis,
        response_records=records,
        storage=project.blueprint,
    )

    db.commit()

    return result
