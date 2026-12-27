from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.quantity import MaterialCategory, TileDimensions


class LabourMethod(str, Enum):
    AREA = "area"          # Method A: area_or_length * labour_rate
    QUANTITY = "quantity"  # Method B: required_quantity * labour_rate


class QuantityAssumptionsInput(BaseModel):
    allowance_length: float = Field(default=0.0, ge=0)
    rounding_mode: Literal["none", "ceil"] = Field(default="none")


class EstimationLineInput(BaseModel):
    region_id: str | int | None = None
    building_section: str = Field(..., min_length=1, max_length=160)
    material_name: str = Field(..., min_length=1, max_length=160)
    material_type: MaterialCategory
    area_or_length: float = Field(..., gt=0)
    is_linear: bool = Field(default=False)

    # Configurable rates & quantity parameters
    material_rate: float = Field(..., ge=0, description="₹ per required unit")
    labour_rate: float = Field(..., ge=0, description="₹ per area/length or required unit")
    labour_method: LabourMethod = Field(default=LabourMethod.AREA)
    coverage: float = Field(default=1.0, gt=0)
    wastage_percentage: float = Field(default=10.0, ge=0, le=100)
    coats: int = Field(default=2, ge=1, le=10)
    tile_dimensions: TileDimensions | None = None
    quantity_assumptions: QuantityAssumptionsInput = Field(
        default_factory=QuantityAssumptionsInput
    )

    @field_validator("material_type", mode="before")
    @classmethod
    def normalize_category(cls, value: object) -> object:
        if isinstance(value, str):
            key = value.strip().lower().replace("-", "_").replace(" ", "_")
            aliases = {
                "stone": "stone_cladding",
                "cladding": "stone_cladding",
                "texture_finish": "texture",
                "glass_railing": "railings",
                "metal_railing": "railings",
                "railing": "railings",
            }
            return aliases.get(key, key)
        return value


class EstimationLineOverride(BaseModel):
    region_id: str | int | None = None
    building_section: str | None = None
    material_rate: float | None = Field(default=None, ge=0)
    labour_rate: float | None = Field(default=None, ge=0)
    labour_method: LabourMethod | None = None
    coverage: float | None = Field(default=None, gt=0)
    wastage_percentage: float | None = Field(default=None, ge=0, le=100)
    coats: int | None = Field(default=None, ge=1, le=10)
    tile_dimensions: TileDimensions | None = None
    quantity_assumptions: QuantityAssumptionsInput | None = None


class EstimationCalculateRequest(BaseModel):
    project_id: str | None = None
    design_version: int = Field(default=1, ge=1)
    save: bool = Field(default=False, description="Persist estimate to SQLite when project_id is provided")
    lines: list[EstimationLineInput] = Field(..., min_length=1)
    overrides: list[EstimationLineOverride] = Field(default_factory=list)


class EstimationLineBreakdown(BaseModel):
    region_id: str | int | None = None
    building_section: str
    material_name: str
    material_type: MaterialCategory
    area_or_length: float
    unit_label: str
    base_quantity: float
    wastage_quantity: float
    required_quantity: float
    quantity_unit: str
    material_rate: float
    material_cost: float
    labour_method: LabourMethod
    labour_rate: float
    labour_cost: float
    total_cost: float
    formula: str
    assumptions: list[str]


class CategoryTotalBreakdown(BaseModel):
    category: MaterialCategory
    material_cost: float
    labour_cost: float
    total_cost: float
    line_count: int


class RateSnapshotMetadata(BaseModel):
    currency: str = "INR"
    symbol: str = "₹"
    disclaimer: str = (
        "Rates are configurable sample values for planning purposes, not verified contractor quotations."
    )
    overrides_applied: int = 0
    calculated_at: datetime


class EstimationCalculateResponse(BaseModel):
    estimate_id: int | None = None
    project_id: str | None = None
    design_version: int = 1
    saved: bool = False
    lines: list[EstimationLineBreakdown]
    category_totals: list[CategoryTotalBreakdown]
    total_material_cost: float
    total_labour_cost: float
    grand_total: float
    assumptions: list[str]
    rate_snapshot: RateSnapshotMetadata
