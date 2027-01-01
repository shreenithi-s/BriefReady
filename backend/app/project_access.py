from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.project import Project


def find_owned_project(db: Session, project_id: str, owner_id: str) -> Project | None:
    statement = (
        select(Project)
        .where(Project.id == project_id, Project.owner_id == owner_id)
        .execution_options(populate_existing=True)
    )

    transaction = db.get_transaction()

    if (
        transaction is not None
        and db.info.get("project_write_transaction") is transaction
        and db.get_bind().dialect.name == "postgresql"
    ):
        statement = statement.with_for_update()

    return db.scalar(statement)


def require_owned_project(db: Session, project_id: str, owner_id: str) -> Project:
    project = find_owned_project(db, project_id, owner_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project
