from pydantic import BaseModel, Field
from app.analysis_schemas import Requirement


class WeightedScore(BaseModel):
    score: float | None = Field(default=None, ge=0, le=100)
    earned_weight: int
    possible_weight: int
    scored_requirements: int
    confirmed_required: int
    unresolved_required: int
    undetermined: int


class CategoryReadiness(WeightedScore):
    category: str
    optional_count: int
    unresolved_optional: int
    not_applicable_count: int


class ProjectReadiness(WeightedScore):
    project_id: str
    project_type: str
    domain: str
    scoring_version: str = "1.0"
    importance_weights: dict[str, int]
    total_requirements: int
    canonical_alias_count: int
    categories: list[CategoryReadiness]
    blocking_requirements: list[Requirement]
    optional_unresolved: list[Requirement]
    domain_uncertainties: list[str]
    pending_response_ids: list[str]
    not_applicable_count: int
    has_blockers: bool
    analysis_current: bool
    eligible_for_final_confirmation: bool
    blueprint_unlocked: bool = False
    blocker_reasons: list[str]
