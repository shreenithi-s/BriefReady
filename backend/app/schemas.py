from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

class ProjectCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    original_request: str = Field(min_length=3, max_length=20000)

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
