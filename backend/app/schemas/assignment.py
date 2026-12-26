from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class DesignVersionCreate(BaseModel):
    label: Optional[str] = Field(default=None, max_length=120)
    duplicate_from_version_id: Optional[int] = None
    set_active: bool = True


class DesignVersionOut(BaseModel):
    id: int
    project_id: int
    version_number: int
    label: str
    is_active: bool
    assignment_count: int = 0
    created_at: datetime

    class Config:
        from_attributes = True


class AssignmentUpsertRequest(BaseModel):
    region_id: int
    material_id: int
    design_version_id: Optional[int] = None  # Defaults to active version
    allow_opening_override: bool = False


class AssignmentRefreshRequest(BaseModel):
    design_version_id: Optional[int] = None
    region_ids: Optional[list[int]] = None  # None refreshes all assignments in version


class MaterialAssignmentOut(BaseModel):
    assignment_id: int
    project_id: int
    design_version_id: int
    version_number: int
    region_id: int
    region_name: str
    region_type: str
    material_id: int
    material_name: str
    saved_material_rate: float
    saved_coverage: float
    saved_labour_rate: float
    saved_wastage_percentage: float
    saved_unit: str
    override_opening_warning: bool
    updated_at: datetime


class AssignmentsBundleOut(BaseModel):
    project_id: int
    active_version_id: int
    versions: list[DesignVersionOut]
    assignments: list[MaterialAssignmentOut]
