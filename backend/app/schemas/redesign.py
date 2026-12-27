from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field

RedesignMode = Literal["overlay", "ai_inpainting", "auto"]


class RedesignRequest(BaseModel):
    design_version: Optional[int] = Field(default=None, description="Version number or ID")
    design_version_id: Optional[int] = None
    mode: RedesignMode = "auto"
    prompt_override: Optional[str] = Field(default=None, max_length=2000)
    blend_strength: float = Field(default=0.65, ge=0.05, le=1.0)
    ai_strength: float = Field(default=0.55, ge=0.1, le=1.0)
    allow_fallback_to_overlay: bool = True


class AssignedMaterialSummary(BaseModel):
    region_id: str
    region_name: str
    region_type: str
    material_id: str
    material_name: str
    excluded_opening: bool = False


class RedesignPreviewOut(BaseModel):
    id: int
    project_id: str
    design_version_id: int
    version_number: int
    requested_mode: str
    mode: str
    status: str
    original_url: str
    output_url: str
    blend_strength: float
    fallback_used: bool
    warning_message: Optional[str] = None
    disclaimer_text: str
    materials_summary: list[AssignedMaterialSummary] = []
    updated_at: datetime

    class Config:
        from_attributes = True
