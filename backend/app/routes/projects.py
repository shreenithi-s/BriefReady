from app.transactions import begin_read_snapshot, begin_write_transaction
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_owner
from app.database import get_db
from app.project_access import require_owned_project
from app.protection import ai_admission
from app.models.project import Project
from app.schemas import ProjectCreate, ProjectRead

router = APIRouter(prefix="/api/projects", tags=["Projects"])

@router.post("", response_model=ProjectRead, status_code=201)
def create_project(
    payload: ProjectCreate,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    project = Project(owner_id=owner_id, **payload.model_dump())
    db.add(project)
    db.commit()
    return require_owned_project(db, project.id, owner_id)

@router.get("", response_model=list[ProjectRead])
def list_projects(
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    statement = (
        select(Project)
        .where(Project.owner_id == owner_id)
        .order_by(Project.created_at.desc())
    )
    return list(db.scalars(statement).all())

@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: str,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    return require_owned_project(db, project_id, owner_id)

from app.services.gemini_service import (
    analyze_request,
    AnalysisError
)


@router.post("/{project_id}/analyze", response_model=ProjectRead)
def analyze_project(
    project_id: str,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
    admit=Depends(ai_admission),
):
    begin_write_transaction(db)
    project = require_owned_project(db, project_id, owner_id)

    if project.analysis is not None:
        return project

    original_request = project.original_request
    admit(owner_id, project_id, "analysis")
    db.rollback()
    try:
        result = analyze_request(original_request)

    except AnalysisError:
        require_owned_project(db, project_id, owner_id)
        raise HTTPException(
            status_code=503,
            detail=(
                "AI analysis unavailable. "
                "Check configuration, quota or response validity."
            )
        )

    begin_write_transaction(db)
    project = require_owned_project(db, project_id, owner_id)

    if project.analysis is not None:
        db.commit()
        return project

    project.analysis = result.model_dump(mode="json")
    project.status = "analyzed"

    db.commit()
    return require_owned_project(db, project_id, owner_id)

from pydantic import ValidationError
from app.analysis_schemas import ProjectAnalysis
from app.radar_schemas import UncertaintyRadar
from app.services.uncertainty_radar import (
    build_uncertainty_radar
)


@router.get(
    "/{project_id}/radar",
    response_model=UncertaintyRadar
)
def get_uncertainty_radar(
    project_id: str,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db)
):
    project = require_owned_project(db, project_id, owner_id)

    if project.analysis is None:
        raise HTTPException(
            status_code=409,
            detail="Project must be analyzed first"
        )

    try:
        analysis = ProjectAnalysis.model_validate(
            project.analysis
        )
    except ValidationError:
        raise HTTPException(
            status_code=500,
            detail="Stored project analysis is invalid"
        )

    return build_uncertainty_radar(
        project.id,
        analysis
    )


from app.models.project import ClientResponse
from app.readiness_schemas import ProjectReadiness
from app.services.readiness_service import build_project_readiness
from app.services.confirmation_service import build_confirmation_status


@router.get(
    "/{project_id}/readiness",
    response_model=ProjectReadiness,
)
def get_project_readiness(
    project_id: str,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    # Read analysis and response history in one SQLite
    # transaction so both belong to a consistent snapshot.
    begin_read_snapshot(db)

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
    )

    records = list(db.scalars(statement).all())

    response_records = [
        {
            "id": record.id,
            "answers": record.answers,
        }
        for record in records
    ]

    readiness = build_project_readiness(
        project_id=project.id,
        analysis=analysis,
        response_records=response_records,
    )

    confirmation_records = [
        {
            "id": record.id,
            "round_number": record.round_number,
            "answers": record.answers,
        }
        for record in records
    ]

    confirmation = build_confirmation_status(
        project_id=project.id,
        original_request=project.original_request,
        analysis=analysis,
        response_records=confirmation_records,
        storage=project.blueprint,
    )

    return readiness.model_copy(
        update={
            "blueprint_unlocked": confirmation.blueprint_unlocked
        }
    )
