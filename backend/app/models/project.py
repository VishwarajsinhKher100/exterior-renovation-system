from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.services.image_quality import MVP_QUALITY_DISCLAIMER


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    name: Mapped[str] = mapped_column(String(160), default="Untitled Renovation")

    original_filename = Column(String, nullable=True)
    stored_filename = Column(String, nullable=True)
    relative_path = Column(String, nullable=True)
    preview_url = Column(String, nullable=True)
    mime_type = Column(String, nullable=True)
    image_format = Column(String, nullable=True)
    file_size_bytes = Column(Integer, nullable=True)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)

    quality_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    quality_issues: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    quality_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    disclaimer: Mapped[str] = mapped_column(
        Text, default=MVP_QUALITY_DISCLAIMER, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    measurements = relationship(
        "RegionMeasurement",
        back_populates="project",
        cascade="all, delete-orphan",
    )
