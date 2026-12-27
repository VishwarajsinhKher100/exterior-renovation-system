from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DesignVersion(Base):
    __tablename__ = "design_versions"
    __table_args__ = (
        UniqueConstraint("project_id", "version_number", name="uq_project_version_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    assignments: Mapped[list["MaterialAssignment"]] = relationship(
        back_populates="version",
        cascade="all, delete-orphan",
    )


class MaterialAssignment(Base):
    __tablename__ = "material_assignments"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "design_version_id",
            "region_id",
            name="uq_assignment_project_version_region",
        ),
    )

    assignment_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    design_version_id: Mapped[int] = mapped_column(
        ForeignKey("design_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    region_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("building_regions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    material_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("materials.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    saved_material_rate: Mapped[float] = mapped_column(Float, nullable=False)
    saved_coverage: Mapped[float] = mapped_column(Float, nullable=False)
    saved_labour_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    saved_wastage_percentage: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    saved_unit: Mapped[str] = mapped_column(String(32), default="sqft", nullable=False)
    override_opening_warning: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    version: Mapped[DesignVersion] = relationship(back_populates="assignments")
