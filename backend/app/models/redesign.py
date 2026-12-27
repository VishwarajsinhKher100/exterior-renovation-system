from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from app.db.session import Base


class RedesignedPreview(Base):
    __tablename__ = "redesigned_previews"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "design_version_id",
            "mode",
            name="uq_preview_project_version_mode",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    design_version_id = Column(
        Integer,
        ForeignKey("design_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Requested vs actually executed mode ("overlay" | "ai_inpainting")
    requested_mode = Column(String(32), nullable=False, default="overlay")
    mode = Column(String(32), nullable=False, default="overlay")
    status = Column(String(32), nullable=False, default="completed")  # completed | fallback | failed

    output_path = Column(String(512), nullable=False)
    output_url = Column(String(512), nullable=False)
    blend_strength = Column(Float, nullable=False, default=0.65)
    prompt_used = Column(Text, nullable=True)

    fallback_used = Column(Boolean, nullable=False, default=False)
    warning_message = Column(Text, nullable=True)
    disclaimer_text = Column(
        Text,
        nullable=False,
        default=(
            "Conceptual approximation/preview only. Not a physically accurate render "
            "or construction-ready architectural drawing."
        ),
    )

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
