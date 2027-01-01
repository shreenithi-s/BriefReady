from datetime import datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from app.analysis_schemas import ProjectAnalysis
from app.brief_schemas import is_structured_brief
from app.protection import limits
from app.services.readiness_service import calculate_weighted_score


class ProjectCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    original_request: str = Field(min_length=3, max_length=20000)

    @field_validator("original_request")
    @classmethod
    def validate_meaningful_request(cls, value: str) -> str:
        if len(value.strip()) < 3:
            raise ValueError("Original request needs at least 3 characters excluding surrounding whitespace")
        if len(value) > limits().request_chars:
            raise ValueError("Original request exceeds its configured length limit")
        return value

class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    original_request: str
    status: str
    analysis: dict | None
    readiness_score: float | None
    blueprint: dict | None
    brief: str | None
    created_at: datetime
    updated_at: datetime

    @field_validator("blueprint", mode="before")
    @classmethod
    def hide_internal_blueprint_storage(cls, value):
        return None

    @field_validator("brief")
    @classmethod
    def hide_structured_brief_storage(cls, value: str | None) -> str | None:
        if value is not None and is_structured_brief(value):
            return None
        return value

    @model_validator(mode="after")
    def derive_readiness_score(self):
        self.readiness_score = None

        if self.analysis is not None:
            try:
                analysis = ProjectAnalysis.model_validate(
                    self.analysis
                )
            except ValidationError:
                return self

            self.readiness_score = calculate_weighted_score(
                analysis.requirements
            ).score

        return self
