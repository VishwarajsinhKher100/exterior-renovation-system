from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class MaterialCategory(str, Enum):
    PAINT = "paint"
    TILES = "tiles"
    STONE_CLADDING = "stone_cladding"
    PANELS = "panels"
    TEXTURE = "texture"
    RAILINGS = "railings"


class TileDimensions(BaseModel):
    width_ft: float = Field(..., gt=0, description="Tile width in feet")
    height_ft: float = Field(..., gt=0, description="Tile height in feet")

    @property
    def area_sq_ft(self) -> float:
        return self.width_ft * self.height_ft


class QuantityCalculationRequest(BaseModel):
    material_type: MaterialCategory = Field(
        ..., description="Exterior material category"
    )
    area_or_length: float = Field(
        ..., gt=0, description="Surface area (sq. ft.) or linear length (running ft.)"
    )
    coverage: float = Field(
        default=1.0,
        gt=0,
        description="Coverage rate (e.g., sq. ft. per litre for paint, or ratio for cladding)",
    )
    wastage_percentage: float = Field(
        default=10.0,
        ge=0,
        le=100,
        description="Wastage allowance percentage (e.g., 10 for 10%)",
    )
    coats: int = Field(
        default=2,
        ge=1,
        le=10,
        description="Number of coats (primarily used for paint)",
    )
    tile_dimensions: TileDimensions | None = Field(
        default=None,
        description="Required when calculating discrete tile counts",
    )
    allowance_length: float = Field(
        default=0.0,
        ge=0,
        description="Explicit additional running-ft allowance (e.g., corner returns/end posts)",
    )
    rounding_mode: Literal["none", "ceil"] = Field(
        default="none",
        description="Optional final rounding mode (tiles always use ceil for whole units)",
    )

    @field_validator("material_type", mode="before")
    @classmethod
    def normalize_material_type(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip().lower().replace("-", "_").replace(" ", "_")
            aliases = {
                "stone": "stone_cladding",
                "cladding": "stone_cladding",
                "stone_cladding": "stone_cladding",
                "texture_finish": "texture",
                "glass_railing": "railings",
                "metal_railing": "railings",
                "railing": "railings",
            }
            return aliases.get(normalized, normalized)
        return value

    @model_validator(mode="after")
    def validate_category_requirements(self) -> "QuantityCalculationRequest":
        if self.material_type == MaterialCategory.TILES and self.tile_dimensions is None:
            raise ValueError("tile_dimensions (width_ft, height_ft) is required for tiles")
        return self


class QuantityCalculationResponse(BaseModel):
    material_type: MaterialCategory
    base_quantity: float
    wastage_quantity: float
    final_required_quantity: float
    unit: str
    formula: str
    assumptions: list[str]
    inputs: dict[str, object]
