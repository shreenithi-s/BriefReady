from pydantic import BaseModel
from app.analysis_schemas import Requirement


class RadarCounts(BaseModel):
    total: int
    confirmed: int
    unclear: int
    missing: int
    conflicting: int
    not_applicable: int
    blocking: int
    unresolved_optional: int
    undetermined: int


class RadarGroups(BaseModel):
    confirmed: list[Requirement]
    unclear: list[Requirement]
    missing: list[Requirement]
    conflicting: list[Requirement]


class UncertaintyRadar(BaseModel):
    project_id: str
    project_type: str
    domain: str
    counts: RadarCounts
    groups: RadarGroups
    blocking_requirements: list[Requirement]
    optional_unresolved: list[Requirement]
    undetermined_requirements: list[Requirement]
    not_applicable_requirements: list[Requirement]
    domain_uncertainties: list[str]
    has_unresolved_decisions: bool
    has_blockers: bool
