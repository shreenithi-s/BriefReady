import hashlib
import json
from datetime import datetime, timezone

from pydantic import ValidationError

from app.analysis_schemas import ProjectAnalysis
from app.confirmation_schemas import (
    ConfirmationRecord,
    ConfirmationStatus,
)
from app.services.readiness_service import build_project_readiness


STORAGE_VERSION = 1


def confirmation_revision(
    project_id: str,
    original_request: str,
    analysis: ProjectAnalysis,
    response_records: list[dict],
) -> str:
    payload = {
        "revision_version": 1,
        "project_id": project_id,
        "original_request": original_request,
        "analysis": analysis.model_dump(mode="json"),
        "response_records": sorted(
            response_records,
            key=lambda record: record["id"],
        ),
    }

    raw = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")

    return hashlib.sha256(raw).hexdigest()


def read_confirmation(storage):
    if not isinstance(storage, dict):
        return None

    if storage.get("storage_version") != STORAGE_VERSION:
        return None

    data = storage.get("confirmation")

    if data is None:
        return None

    try:
        return ConfirmationRecord.model_validate(data)
    except ValidationError:
        return None


def build_confirmation_status(
    project_id: str,
    original_request: str,
    analysis: ProjectAnalysis,
    response_records: list[dict],
    storage: dict | None,
) -> ConfirmationStatus:

    readiness = build_project_readiness(
        project_id,
        analysis,
        response_records,
    )

    revision = confirmation_revision(
        project_id,
        original_request,
        analysis,
        response_records,
    )

    confirmation = read_confirmation(storage)

    current = (
        confirmation is not None
        and confirmation.revision == revision
        and readiness.eligible_for_final_confirmation
    )

    if current:
        state = "confirmed"
    elif confirmation is not None:
        state = "stale"
    else:
        state = "unconfirmed"

    return ConfirmationStatus(
        project_id=project_id,
        revision=revision,
        eligible_for_final_confirmation=(
            readiness.eligible_for_final_confirmation
        ),
        confirmation_state=state,
        confirmation=confirmation,
        blueprint_unlocked=current,
        blocker_reasons=readiness.blocker_reasons,
    )


def create_confirmation_storage(
    revision: str,
) -> dict:

    confirmation = ConfirmationRecord(
        revision=revision,
        confirmed_at=datetime.now(timezone.utc).isoformat(),
        confirmed=True,
    )

    return {
        "storage_version": STORAGE_VERSION,
        "confirmation": confirmation.model_dump(mode="json"),
        "blueprint": None,
    }
