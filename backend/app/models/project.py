from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import UniqueConstraint, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

def utc_now():
    return datetime.now(timezone.utc)

class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid4())
    )
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    original_request: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    readiness_score: Mapped[float | None] = mapped_column(nullable=True)
    blueprint: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    brief: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    responses: Mapped[list["ClientResponse"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan"
    )

class ClientResponse(Base):
    __tablename__ = "client_responses"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "idempotency_key",
            name="uq_response_project_idempotency"
        ),
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id"), index=True
    )
    round_number: Mapped[int] = mapped_column(default=1)
    answers: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    project: Mapped["Project"] = relationship(back_populates="responses")
