from datetime import datetime

from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    ValidationError,
    model_validator,
)

from app.analysis_schemas import ProjectAnalysis
from app.services.readiness_service import calculate_weighted_score


class ProjectCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    original_request: str = Field(
        min_length=3,
        max_length=20000,
    )


from pydantic import field_validator as blueprint_field_validator

class ProjectRead(BaseModel):
    @blueprint_field_validator("blueprint", mode="before")
    @classmethod
    def hide_internal_blueprint_storage(cls, value):
        return None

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
