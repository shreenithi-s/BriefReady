from datetime import datetime, timezone
from secrets import token_hex
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.brief_schemas import (
    BriefDocument,
    BriefGenerateRequest,
    BriefNarrative,
    BriefRead,
    BriefStorage,
    BriefUpdateRequest,
    Revision,
)
from app.auth import require_owner
from app.database import get_db
from app.project_access import require_owned_project
from app.models.project import Project
from app.routes.blueprints import current_blueprint
from app.routes.confirmation import load_confirmation_context
from app.services.brief_pdf import UnsupportedPdfText, pdf_filename, render_brief_pdf
from app.services.brief_service import (
    BriefSource,
    InvalidBriefStorage,
    build_brief_source,
    read_brief,
    serialize_brief,
)


router = APIRouter(prefix="/api/projects", tags=["Project Briefs"])


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status, detail={"code": code, "message": message},
        headers={"Cache-Control": "no-store"},
    )


def _load(db: Session, project_id: str, owner_id: str) -> tuple[Project, BriefSource | None, BriefRead]:
    try:
        project, analysis, records, confirmation = load_confirmation_context(db, project_id, owner_id)
    except HTTPException as exc:
        if exc.status_code != 409:
            raise
        # The confirmation loader rejects projects without analysis.
        project = require_owned_project(db, project_id, owner_id)
        source = None
    else:
        blueprint = current_blueprint(project, analysis, confirmation)
        source = build_brief_source(project, analysis, records, confirmation, blueprint)

    try:
        return project, source, read_brief(project, source)
    except InvalidBriefStorage as exc:
        raise _error(500, "invalid_brief_storage", "The saved brief could not be read.") from exc


def _check_revisions(
    source: BriefSource | None, current: BriefRead,
    expected_source_revision: str, expected_edit_revision: str | None,
) -> BriefSource:
    if source is None:
        raise _error(409, "missing_analysis", "Analyze the project before generating a brief.")
    if source.revision != expected_source_revision:
        raise _error(409, "source_revision_conflict", "The project source changed. Reload the brief.")
    if current.edit_revision != expected_edit_revision:
        raise _error(409, "edit_revision_conflict", "The saved brief changed. Reload the brief.")
    return source


def _save(
    project: Project, source: BriefSource, current: BriefRead, document: BriefDocument,
) -> BriefRead:
    project.brief = serialize_brief(BriefStorage(
        storage_version=1, document=document, legacy_text=current.legacy_text,
    ))
    return read_brief(project, source)


@router.get("/{project_id}/brief", response_model=BriefRead)
def get_brief(
    project_id: str, response: Response,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        db.connection().exec_driver_sql("BEGIN")
        _, _, current = _load(db, project_id, owner_id)
        return current


class BriefPdfResponse(Response):
    media_type = "application/pdf"


@router.get("/{project_id}/brief/pdf", response_class=BriefPdfResponse)
def download_brief_pdf(
    project_id: str,
    expected_source_revision: Annotated[Revision, Query()],
    expected_edit_revision: Annotated[Revision, Query()],
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    # Capture the validated document while the project and its source agree.
    # Release the SQLite snapshot before starting any rendering.
    try:
        with db.begin():
            db.connection().exec_driver_sql("BEGIN")
            _, source, current = _load(db, project_id, owner_id)
            document = current.brief
            if document is None:
                raise _error(409, "brief_not_generated", "Generate a structured brief before downloading a PDF.")
            if current.status == "stale":
                raise _error(409, "source_revision_conflict", "Regenerate the stale brief before downloading a PDF.")
            _check_revisions(source, current, expected_source_revision, expected_edit_revision)
    except HTTPException as exc:
        exc.headers = {**(exc.headers or {}), "Cache-Control": "no-store"}
        raise

    try:
        content = render_brief_pdf(document)
    except UnsupportedPdfText as exc:
        codes = ", ".join(f"U+{code:04X}" for code in exc.codepoints)
        raise _error(
            422, "pdf_unsupported_text",
            f"The PDF fonts cannot safely render some characters in this brief ({codes}). "
            "You can still copy the full brief as text.",
        ) from exc
    except Exception as exc:
        raise _error(500, "pdf_generation_failed", "The PDF could not be generated. Please try again.") from exc

    return BriefPdfResponse(content, headers={
        "Content-Disposition": f'attachment; filename="{pdf_filename(document.snapshot.title)}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/{project_id}/brief", response_model=BriefRead)
def generate_brief(
    project_id: str, payload: BriefGenerateRequest, response: Response,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        project, source, current = _load(db, project_id, owner_id)
        source = _check_revisions(source, current, payload.expected_source_revision, payload.expected_edit_revision)

        if current.status != "not_generated" and not payload.acknowledge_regeneration:
            raise _error(
                409, "acknowledgement_required",
                "Acknowledge regeneration or legacy conversion before proceeding.",
            )
        if current.status in ("draft", "finalized"):
            return current

        now = datetime.now(timezone.utc)
        document = BriefDocument(
            source_revision=source.revision, edit_revision=token_hex(32),
            generated_as=source.generated_as, generated_at=now, updated_at=now,
            snapshot=source.snapshot,
            narrative=current.brief.narrative if current.brief else BriefNarrative(),
        )
        return _save(project, source, current, document)


@router.patch("/{project_id}/brief", response_model=BriefRead)
def update_brief(
    project_id: str, payload: BriefUpdateRequest, response: Response,
    owner_id: str = Depends(require_owner),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        project, source, current = _load(db, project_id, owner_id)
        source = _check_revisions(source, current, payload.expected_source_revision, payload.expected_edit_revision)

        if current.brief is None:
            raise _error(409, "brief_not_generated", "Generate a structured brief before editing.")
        if current.status == "stale":
            raise _error(409, "source_revision_conflict", "Regenerate the stale brief before editing.")

        narrative = current.brief.narrative.model_copy(
            update=payload.narrative.model_dump(exclude_unset=True),
        )
        if narrative == current.brief.narrative:
            return current
        document = current.brief.model_copy(update={
            "narrative": narrative,
            "edit_revision": token_hex(32),
            "updated_at": datetime.now(timezone.utc),
        })
        return _save(project, source, current, document)
