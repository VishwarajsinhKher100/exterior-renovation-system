from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DesignVersionCreate(BaseModel):
    label: str | None = Field(default=None, max_length=120)
    duplicate_from_version_id: int | None = None
    set_active: bool = True


class DesignVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: str
    version_number: int
    label: str
    is_active: bool
    assignment_count: int = 0
    created_at: datetime


class AssignmentUpsertRequest(BaseModel):
    region_id: str
    material_id: str
    design_version_id: int | None = None
    allow_opening_override: bool = False


class AssignmentRefreshRequest(BaseModel):
    design_version_id: int | None = None
    region_ids: list[str] | None = None


class MaterialAssignmentOut(BaseModel):
    assignment_id: int
    project_id: str
    design_version_id: int
    version_number: int
    region_id: str
    region_name: str
    region_type: str
    material_id: str
    material_name: str
    saved_material_rate: float
    saved_coverage: float
    saved_labour_rate: float
    saved_wastage_percentage: float
    saved_unit: str
    override_opening_warning: bool
    updated_at: datetime


class AssignmentsBundleOut(BaseModel):
    project_id: str
    active_version_id: int
    versions: list[DesignVersionOut]
    assignments: list[MaterialAssignmentOut]
