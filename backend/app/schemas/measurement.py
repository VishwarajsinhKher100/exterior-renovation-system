from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

MeasurementMethod = Literal[
    "user_measured",
    "reference_based",
    "assumption_based",
    "manual_correction",
]
MeasurementUnit = Literal["sq. ft.", "running ft."]


class ReferenceScaleInput(BaseModel):
    reference_label: str = Field(default="Standard exterior door", max_length=120)
    real_world_feet: float = Field(gt=0, le=500)
    pixel_span: float = Field(gt=0, le=100000)
    is_assumption: bool = False
    plane_note: str = Field(
        default="Front elevation plane; verify depth/perspective before applying to side walls.",
        max_length=400,
    )

    @property
    def feet_per_pixel(self) -> float:
        return self.real_world_feet / self.pixel_span


class RegionMeasurementInput(BaseModel):
    region_id: str = Field(min_length=1, max_length=36)
    region_type: str = Field(min_length=1, max_length=64)
    measurement_method: MeasurementMethod = "assumption_based"
    unit: MeasurementUnit = "sq. ft."

    width: float | None = Field(default=None, ge=0)
    height: float | None = Field(default=None, ge=0)
    depth: float | None = Field(default=None, ge=0)
    exposed_sides: int | None = Field(default=None, ge=1, le=4)

    # Pixel-derived spans (optional when using reference_scale)
    pixel_width: float | None = Field(default=None, gt=0)
    pixel_height: float | None = Field(default=None, gt=0)
    pixel_length: float | None = Field(default=None, gt=0)

    # Direct overrides
    openings_deducted: float = Field(default=0.0, ge=0)
    opening_region_ids: list[str] = Field(default_factory=list)
    area_or_length_override: float | None = Field(default=None, ge=0)
    reference_or_assumption_note: str = Field(default="", max_length=500)
    confirmed: bool = False

    @model_validator(mode="after")
    def validate_method_transparency(self) -> "RegionMeasurementInput":
        if self.measurement_method == "assumption_based" and not self.reference_or_assumption_note.strip():
            self.reference_or_assumption_note = (
                "Default pre-construction assumption (not a certified architectural survey)."
            )
        return self


class MeasurementBatchRequest(BaseModel):
    reference_scale: ReferenceScaleInput | None = None
    items: list[RegionMeasurementInput] = Field(min_length=1)

    @field_validator("items")
    @classmethod
    def reject_duplicate_regions(cls, items: list[RegionMeasurementInput]) -> list[RegionMeasurementInput]:
        seen: set[str] = set()
        for item in items:
            if item.region_id in seen:
                raise ValueError(f"Duplicate measurement entry for region_id={item.region_id}")
            seen.add(item.region_id)
        return items


class RegionMeasurementResponse(BaseModel):
    id: int
    project_id: str
    region_id: str
    region_label: str | None = None
    region_type: str
    measurement_method: MeasurementMethod
    width: float | None
    height: float | None
    depth: float | None
    exposed_sides: int | None
    openings_deducted: float
    area_or_length: float
    unit: MeasurementUnit
    reference_or_assumption_note: str
    confirmed: bool
    warnings: list[str] = Field(default_factory=list)
    updated_at: datetime

    model_config = {"from_attributes": True}


class CategorySummary(BaseModel):
    category: str
    unit: MeasurementUnit
    total: float
    region_count: int
    deduplicated_from_count: int


class MeasurementSummaryResponse(BaseModel):
    project_id: str
    feet_per_pixel: float | None = None
    disclaimer: str
    warnings: list[str]
    items: list[RegionMeasurementResponse]
    by_category: list[CategorySummary]
    cladding_total_sq_ft: float
    wall_net_area_sq_ft: float
    railing_running_ft: float
