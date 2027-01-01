from datetime import datetime
from math import isfinite
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.protection import limits


InputType = Literal["text", "long_text", "number", "date", "single_choice", "multiple_choice", "yes_no"]


class ClarificationGroup(BaseModel):
    requirement_ids: list[str]


class ClarificationGrouping(BaseModel):
    groups: list[ClarificationGroup] = Field(default_factory=list)


class ClarificationQuestion(BaseModel):
    id: str
    requirement_ids: list[str]
    category: str
    text: str
    reason: str
    priority: Literal["high", "medium", "low"]
    blocking: bool
    input_type: InputType
    options: list[str] = Field(default_factory=list)
    allow_other: bool = False


class ClarificationForm(BaseModel):
    project_id: str
    revision: str
    questions: list[ClarificationQuestion]


class AnswerInput(BaseModel):
    question_id: str = Field(max_length=256)
    value: Any = None
    skipped: bool = False
    not_applicable: bool = False
    correction_of: str | None = Field(default=None, max_length=64)

    @field_validator("value")
    @classmethod
    def bound_value(cls, value):
        policy = limits()
        if value is None or isinstance(value, (bool, int)) or (isinstance(value, float) and isfinite(value)):
            return value
        if isinstance(value, str) and len(value) <= policy.answer_chars:
            return value
        if isinstance(value, list) and len(value) <= policy.choice_count and all(
            isinstance(item, str) and len(item) <= policy.answer_chars for item in value
        ):
            return value
        raise ValueError("Answer exceeds the input limits or has an unsupported shape")


class ResponseSubmission(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=128)
    form_revision: str = Field(max_length=128)
    answers: list[AnswerInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_questions(self):
        if len(self.answers) > limits().answer_count:
            raise ValueError("Too many answers were submitted")
        ids = [answer.question_id for answer in self.answers]
        if len(ids) != len(set(ids)):
            raise ValueError("A question may be answered only once per submission")
        return self


class ResponseRecord(BaseModel):
    id: str
    project_id: str
    round_number: int
    answers: dict[str, Any]
    created_at: datetime


class ResponseHistory(BaseModel):
    project_id: str
    responses: list[ResponseRecord]


class ResponseSubmissionResult(BaseModel):
    response_id: str
    round_number: int
    processing_state: Literal["saved", "processing", "analyzed", "failed"]
    duplicate: bool = False
    analysis_updated: bool
    detail: str


class AnalysisResult(BaseModel):
    project_id: str
    processing_state: Literal["analyzed", "pending", "failed"]
    analysis: dict[str, Any]
