from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project import Project
from app.schemas import ProjectCreate, ProjectRead

router = APIRouter(prefix="/api/projects", tags=["Projects"])

@router.post("", response_model=ProjectRead, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    project = Project(**payload.model_dump())
    db.add(project)
    db.commit()
    db.refresh(project)
    return project

@router.get("", response_model=list[ProjectRead])
def list_projects(db: Session = Depends(get_db)):
    statement = select(Project).order_by(Project.created_at.desc())
    return list(db.scalars(statement).all())

@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)

    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    return project

from app.services.gemini_service import (
    analyze_request,
    AnalysisError
)


@router.post("/{project_id}/analyze", response_model=ProjectRead)
def analyze_project(
    project_id: str,
    db: Session = Depends(get_db)
):
    project = db.get(Project, project_id)

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    if project.analysis is not None:
        return project

    try:
        result = analyze_request(
            project.original_request
        )

    except AnalysisError:
        raise HTTPException(
            status_code=503,
            detail=(
                "AI analysis unavailable. "
                "Check configuration, quota or response validity."
            )
        )

    project.analysis = result.model_dump(mode="json")
    project.status = "analyzed"

    db.commit()
    db.refresh(project)

    return project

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
    db: Session = Depends(get_db)
):
    project = db.get(Project, project_id)

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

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
