from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BlueprintRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


class ScopeRequirement(BaseModel):
    id: str
    name: str
    description: str
    category: str
    importance: str
    evidence: list[str]


class BlueprintTask(BaseModel):
    id: str
    title: str
    action: str
    requirement_ids: list[str]
    depends_on: list[str]
    acceptance_checks: list[str]


class BlueprintMilestone(BaseModel):
    title: str
    objective: str
    task_ids: list[str]


class BlueprintDeliverable(BaseModel):
    title: str
    description: str
    requirement_ids: list[str]
    acceptance_criteria: list[str]


class BlueprintRisk(BaseModel):
    risk: str
    mitigation: str
    requirement_ids: list[str]


class BlueprintPlan(BaseModel):
    objective: str
    implementation_strategy: str
    tasks: list[BlueprintTask]
    milestones: list[BlueprintMilestone]
    deliverables: list[BlueprintDeliverable]
    risks: list[BlueprintRisk]
    recommendations: list[str]


class BlueprintRecord(BaseModel):
    revision: str
    generated_at: str
    confirmed_scope: list[ScopeRequirement]
    plan: BlueprintPlan


class BlueprintStatus(BaseModel):
    project_id: str
    revision: str
    confirmation_state: Literal["unconfirmed", "confirmed", "stale"]
    blueprint_unlocked: bool
    state: Literal[
        "locked",
        "not_generated",
        "generating",
        "generated",
        "stale",
    ]
    blocker_reasons: list[str]
    blueprint: BlueprintRecord | None = None
