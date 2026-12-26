from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MaterialCategory(str, Enum):
    PAINT = "Paint"
    STONE_CLADDING = "Stone Cladding"
    TILES = "Tiles"
    TEXTURE_FINISH = "Texture Finish"
    GLASS_RAILING = "Glass Railing"
    METAL_RAILING = "Metal Railing"
    PANELS = "Panels"


DEMO_RATE_DISCLAIMER = (
    "Rates are configurable demonstration values for pre-construction planning only "
    "— not verified market quotations."
)


class MaterialBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    category: MaterialCategory
    description: str = Field(default="", max_length=1000)
    unit: str = Field(..., min_length=1, max_length=32)
    coverage_per_unit: float = Field(..., gt=0)
    material_rate: float = Field(..., ge=0)
    labour_rate: float = Field(default=0.0, ge=0)
    wastage_percentage: float = Field(default=5.0, ge=0, le=100)
    preview_image: str = Field(default="", max_length=255)

    @field_validator("name", "unit", "description", "preview_image")
    @classmethod
    def _strip_strings(cls, v: str) -> str:
        return v.strip()


class MaterialCreate(MaterialBase):
    material_id: Optional[str] = Field(default=None, min_length=1, max_length=36)


class MaterialUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    category: Optional[MaterialCategory] = None
    description: Optional[str] = Field(default=None, max_length=1000)
    unit: Optional[str] = Field(default=None, min_length=1, max_length=32)
    coverage_per_unit: Optional[float] = Field(default=None, gt=0)
    material_rate: Optional[float] = Field(default=None, ge=0)
    labour_rate: Optional[float] = Field(default=None, ge=0)
    wastage_percentage: Optional[float] = Field(default=None, ge=0, le=100)
    preview_image: Optional[str] = Field(default=None, max_length=255)


class MaterialResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    material_id: str
    name: str
    category: str
    description: str
    unit: str
    coverage_per_unit: float
    material_rate: float
    labour_rate: float
    wastage_percentage: float
    preview_image: str
    rate_disclaimer: str = DEMO_RATE_DISCLAIMER
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
