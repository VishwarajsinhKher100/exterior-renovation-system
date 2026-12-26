from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from db.session import Base  # Adjust to match existing Base import


class DesignVersion(Base):
    __tablename__ = "design_versions"
    __table_args__ = (
        UniqueConstraint("project_id", "version_number", name="uq_project_version_number"),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    label = Column(String(120), nullable=False)  # e.g., "Design 1: White paint + stone cladding"
    is_active = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    assignments = relationship(
        "MaterialAssignment",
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

    assignment_id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    design_version_id = Column(
        Integer,
        ForeignKey("design_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    region_id = Column(Integer, ForeignKey("regions.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False, index=True)

    # Immutable snapshots captured at assignment or explicit refresh time
    saved_material_rate = Column(Float, nullable=False)
    saved_coverage = Column(Float, nullable=False)
    saved_labour_rate = Column(Float, nullable=False, default=0.0)
    saved_wastage_percentage = Column(Float, nullable=False, default=0.0)
    saved_unit = Column(String(32), nullable=False, default="sqft")
    override_opening_warning = Column(Boolean, default=False, nullable=False)

    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    version = relationship("DesignVersion", back_populates="assignments")
