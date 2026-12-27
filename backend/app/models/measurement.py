from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class RegionMeasurement(Base):
    __tablename__ = "region_measurements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    region_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("building_regions.id", ondelete="CASCADE"), index=True, nullable=False
    )

    region_type: Mapped[str] = mapped_column(String(64), nullable=False)
    measurement_method: Mapped[str] = mapped_column(String(32), nullable=False)
    # user_measured | reference_based | assumption_based | manual_correction

    width: Mapped[float | None] = mapped_column(Float, nullable=True)
    height: Mapped[float | None] = mapped_column(Float, nullable=True)
    depth: Mapped[float | None] = mapped_column(Float, nullable=True)
    exposed_sides: Mapped[int | None] = mapped_column(Integer, nullable=True)

    openings_deducted: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    area_or_length: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)  # sq. ft. | running ft.

    reference_or_assumption_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    project = relationship("Project", back_populates="measurements")
    region = relationship("BuildingRegion")
