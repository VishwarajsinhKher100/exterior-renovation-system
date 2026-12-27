from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class RegionSource(str, Enum):
    MANUAL = "manual"
    AI_ASSISTED = "ai_assisted"


class PromptPoint(BaseModel):
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    label: Literal[1, 0] = 1  # 1 = positive (include), 0 = negative (exclude)


class BoundingBoxPrompt(BaseModel):
    x_min: float = Field(..., ge=0.0, le=1.0)
    y_min: float = Field(..., ge=0.0, le=1.0)
    x_max: float = Field(..., ge=0.0, le=1.0)
    y_max: float = Field(..., ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_order(self) -> "BoundingBoxPrompt":
        if self.x_max <= self.x_min or self.y_max <= self.y_min:
            raise ValueError("Bounding box max coordinates must be greater than min.")
        return self


class SegmentAssistRequest(BaseModel):
    points: list[PromptPoint] = Field(default_factory=list)
    box: BoundingBoxPrompt | None = None
    max_candidates: int = Field(default=3, ge=1, le=5)

    @model_validator(mode="after")
    def require_prompt(self) -> "SegmentAssistRequest":
        if not self.points and self.box is None:
            raise ValueError("Provide at least one prompt point or a bounding box.")
        return self


class CandidateMaskPolygon(BaseModel):
    candidate_id: str
    source: Literal["ai_assisted"] = "ai_assisted"
    adapter: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    polygon_coordinates: list[PolygonPoint]
    preview_mask_url: str | None = None
    requires_manual_label: bool = True
    note: str = (
        "Class-agnostic mask suggestion. Assign a building-component label "
        "and verify vertices before saving."
    )


class SegmentAssistResponse(BaseModel):
    project_id: str
    available: bool
    status: Literal["ok", "fallback", "disabled", "error"]
    adapter: str
    message: str
    candidates: list[CandidateMaskPolygon] = Field(default_factory=list)


class RegionType(str, Enum):
    MAIN_WALL = "Main Wall"
    BALCONY = "Balcony"
    GLASS_RAILING = "Glass Railing"
    METAL_RAILING = "Metal Railing"
    PILLAR = "Pillar"
    PARAPET_WALL = "Parapet Wall"
    GATE_AREA = "Gate Area"
    WINDOW = "Window"
    ROOF_EDGE = "Roof Edge"


OPENING_REGION_TYPES = {RegionType.WINDOW}


class PolygonPoint(BaseModel):
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)


def compute_normalized_polygon_area(points: list[PolygonPoint]) -> float:
    n = len(points)
    if n < 3:
        return 0.0
    area = 0.0
    for i in range(n):
        p1 = points[i]
        p2 = points[(i + 1) % n]
        area += p1.x * p2.y - p2.x * p1.y
    return abs(area) * 0.5


class RegionBase(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=32)
    region_type: RegionType
    is_opening: bool | None = None
    source: RegionSource = RegionSource.MANUAL
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    polygon_coordinates: list[PolygonPoint] = Field(..., min_length=3)
    estimated_width_m: float | None = Field(default=None, gt=0)
    estimated_height_m: float | None = Field(default=None, gt=0)
    estimated_area_m2: float | None = Field(default=None, gt=0)
    confirmed: bool = False
    is_exclusion: bool | None = None

    @field_validator("polygon_coordinates")
    @classmethod
    def validate_non_degenerate_polygon(
        cls, points: list[PolygonPoint]
    ) -> list[PolygonPoint]:
        if len(points) < 3:
            raise ValueError("Polygon must contain at least 3 vertices.")
        area = compute_normalized_polygon_area(points)
        if area < 1e-5:
            raise ValueError("Polygon is degenerate or has zero area.")
        return points

    @model_validator(mode="after")
    def sync_opening_flag(self) -> "RegionBase":
        if self.region_type in OPENING_REGION_TYPES:
            self.is_opening = True
            self.is_exclusion = True
        else:
            if self.is_opening is None:
                self.is_opening = False
            if self.is_exclusion is None:
                self.is_exclusion = self.is_opening
        return self


class RegionCreate(RegionBase):
    pass


class RegionUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=32)
    region_type: RegionType | None = None
    is_opening: bool | None = None
    source: RegionSource | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    polygon_coordinates: list[PolygonPoint] | None = Field(default=None, min_length=3)
    estimated_width_m: float | None = Field(default=None, gt=0)
    estimated_height_m: float | None = Field(default=None, gt=0)
    estimated_area_m2: float | None = Field(default=None, gt=0)
    confirmed: bool | None = None
    is_exclusion: bool | None = None

    @field_validator("polygon_coordinates")
    @classmethod
    def validate_updated_polygon(
        cls, points: list[PolygonPoint] | None
    ) -> list[PolygonPoint] | None:
        if points is None:
            return None
        if len(points) < 3 or compute_normalized_polygon_area(points) < 1e-5:
            raise ValueError("Updated polygon must have >= 3 vertices and non-zero area.")
        return points


class RegionResponse(BaseModel):
    region_id: str
    project_id: str
    label: str
    region_type: RegionType
    is_opening: bool
    source: RegionSource = RegionSource.MANUAL
    confidence: float | None = None
    polygon_coordinates: list[PolygonPoint]
    estimated_width_m: float | None
    estimated_height_m: float | None
    estimated_area_m2: float | None
    confirmed: bool
    mask_url: str
    created_at: datetime
    updated_at: datetime
    is_exclusion: bool | None = None
    mask_width: int | None = None
    mask_height: int | None = None
    mask_sha256: str | None = None


class RegionListResponse(BaseModel):
    project_id: str
    regions: list[RegionResponse]
    all_confirmed: bool