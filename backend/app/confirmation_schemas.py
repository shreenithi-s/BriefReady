from typing import Literal

from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    StrictBool,
    field_validator,
)


class ConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def require_explicit_confirmation(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation must be true")
        return value


class ConfirmationRecord(ConfirmationRequest):
    confirmed_at: str


class ConfirmationStatus(BaseModel):
    project_id: str
    revision: str
    eligible_for_final_confirmation: bool
    confirmation_state: Literal["unconfirmed", "confirmed", "stale"]
    confirmation: ConfirmationRecord | None = None
    blueprint_unlocked: bool = False
    blocker_reasons: list[str]
