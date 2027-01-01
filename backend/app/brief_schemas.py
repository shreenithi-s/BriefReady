from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.analysis_schemas import Requirement
from app.blueprint_schemas import ScopeRequirement
from app.clarification_schemas import ClarificationQuestion
from app.radar_schemas import RadarGroups


BRIEF_STORAGE_MARKER = "BRIEFREADY_STRUCTURED_BRIEF"
BRIEF_STORAGE_PREFIX = BRIEF_STORAGE_MARKER + "\n"
Revision = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NarrativeText = Annotated[str, Field(max_length=4000)]
GeneratedStatus = Literal["draft", "finalized"]
BriefStatus = Literal["not_generated", "legacy", "draft", "finalized", "stale"]


def is_structured_brief(value: str) -> bool:
    return value.lstrip().startswith(BRIEF_STORAGE_MARKER)


class BriefNarrativeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overview_notes: NarrativeText | None = None
    objective_notes: NarrativeText | None = None


class BriefNarrative(BriefNarrativeInput):
    provenance: Literal["user_authored"] = "user_authored"


class BriefGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_source_revision: Revision
    expected_edit_revision: Revision | None
    acknowledge_regeneration: StrictBool = False


class BriefUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_source_revision: Revision
    expected_edit_revision: Revision
    narrative: BriefNarrativeInput

    @model_validator(mode="after")
    def require_an_edit(self):
        if not self.narrative.model_fields_set:
            raise ValueError("Provide at least one narrative field")
        return self


class BriefEntry(BaseModel):
    text: str
    provenance: Literal["client_evidence", "analysis_candidate", "blueprint_plan"]
    requirement_ids: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class BriefReadiness(BaseModel):
    score: float | None
    scoring_version: str
    earned_weight: int
    possible_weight: int
    status: Literal[
        "analysis_outdated", "needs_clarification", "ready_for_confirmation", "scope_confirmed"
    ]
    analysis_current: bool
    pending_response_ids: list[str]
    blocker_reasons: list[str]


class BriefClarificationAnswer(BaseModel):
    question_id: str
    question_text: str | None
    requirement_ids: list[str]
    value: str | bool | int | float | list[str] | None
    skipped: bool = False
    not_applicable: bool = False
    correction_of: str | None = None


class BriefClarificationResponse(BaseModel):
    response_id: str
    round_number: int
    processing_state: Literal["saved", "processing", "analyzed", "failed", "unknown"]
    pending_analysis: bool
    answers: list[BriefClarificationAnswer]


class BriefBlueprintSummary(BaseModel):
    revision: Revision
    generated_at: str
    objective: str
    implementation_strategy: str
    milestones: list[str]
    deliverables: list[BriefEntry]
    task_count: int


class BriefRequirementGroups(RadarGroups):
    pending_review: list[Requirement]


class BriefSnapshot(BaseModel):
    title: str
    original_request: str
    project_type: str
    domain: str
    analysis_overview: str
    objectives: list[BriefEntry]
    requirements: BriefRequirementGroups
    domain_uncertainties: list[str]
    outstanding_questions: list[ClarificationQuestion]
    deliverables: list[BriefEntry]
    constraints: list[BriefEntry]
    budget: list[BriefEntry]
    timeline: list[BriefEntry]
    definition_of_done: list[BriefEntry]
    acceptance_criteria: list[BriefEntry]
    readiness: BriefReadiness
    confirmation_state: Literal["unconfirmed", "confirmed", "stale"]
    confirmed_scope: list[ScopeRequirement] | None
    blueprint_summary: BriefBlueprintSummary | None
    clarification_responses: list[BriefClarificationResponse]


class BriefDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_revision: Revision
    edit_revision: Revision
    generated_as: GeneratedStatus
    generated_at: datetime
    updated_at: datetime
    snapshot: BriefSnapshot
    narrative: BriefNarrative


class BriefStorage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    storage_version: Annotated[int, Field(strict=True, ge=1, le=1)]
    document: BriefDocument
    legacy_text: str | None = None


class BriefRead(BaseModel):
    project_id: str
    status: BriefStatus
    current_source_revision: Revision | None
    edit_revision: Revision | None
    brief: BriefDocument | None = None
    legacy_text: str | None = None
