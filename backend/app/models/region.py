from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BuildingRegion(Base):
    __tablename__ = "building_regions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(32), nullable=False)  # e.g., R1, R2
    region_type: Mapped[str] = mapped_column(String(64), nullable=False)
    is_opening: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Normalized [0.0, 1.0] vertices: [{"x": 0.1, "y": 0.2}, ...]
    polygon_coordinates: Mapped[list[dict[str, float]]] = mapped_column(
        JSON, nullable=False
    )

    estimated_width_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_height_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_area_m2: Mapped[float | None] = mapped_column(Float, nullable=True)

    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mask_relative_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mask_url: Mapped[str] = mapped_column(String(512), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    is_exclusion: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mask_width: Mapped[int | None] = mapped_column(nullable=True)
    mask_height: Mapped[int | None] = mapped_column(nullable=True)
    mask_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
