from typing import Literal
from pydantic import BaseModel, Field, model_validator


class Requirement(BaseModel):
    id: str
    category: str
    name: str
    description: str

    status: Literal[
        "confirmed",
        "unclear",
        "missing",
        "conflicting"
    ]

    applicability: Literal[
        "required",
        "optional",
        "not_applicable",
        "undetermined"
    ]

    source: Literal[
        "client_request",
        "knowledge_base",
        "ai_discovery"
    ]

    importance: Literal["high", "medium", "low"]

    evidence: list[str]
    clarification_question: str | None

    @model_validator(mode="after")
    def validate_requirement(self):
        if self.status == "confirmed" and not self.evidence:
            raise ValueError(
                "Confirmed requirements need client evidence"
            )

        if self.applicability == "not_applicable":
            if self.status != "confirmed":
                raise ValueError(
                    "Non-applicability must be confirmed"
                )

        unresolved = (
            self.status != "confirmed"
            or self.applicability == "undetermined"
        )

        if unresolved and not (
            self.clarification_question
            and self.clarification_question.strip()
        ):
            raise ValueError(
                "Unresolved requirements need clarification"
            )

        return self


class ProjectAnalysis(BaseModel):
    project_type: str
    domain: str
    summary: str
    domain_uncertainties: list[str]
    requirements: list[Requirement] = Field(min_length=1)
    deliverables: list[str]

    @model_validator(mode="after")
    def validate_unique_ids(self):
        ids = [item.id for item in self.requirements]

        if len(ids) != len(set(ids)):
            raise ValueError("Requirement IDs must be unique")

        return self
