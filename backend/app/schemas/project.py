from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class ImageDimensions(BaseModel):
    width: int
    height: int


class ValidationIssue(BaseModel):
    code: str
    level: Literal["error", "warning", "info"]
    message: str


class ImageQualityReport(BaseModel):
    status: Literal["passed", "warning", "failed"]
    is_valid: bool
    width: int = 0
    height: int = 0
    metrics: dict[str, float] = Field(default_factory=dict)
    warnings: list[ValidationIssue] = Field(default_factory=list)
    errors: list[ValidationIssue] = Field(default_factory=list)
    messages: list[str] = Field(default_factory=list)
    disclaimer: str


class UploadedImageInfo(BaseModel):
    filename: str
    stored_filename: str
    preview_url: str
    mime_type: str
    format: str
    file_size_bytes: int
    dimensions: ImageDimensions


class ProjectUploadResponse(BaseModel):
    project_id: str
    project_name: str
    image_metadata: UploadedImageInfo
    quality: ImageQualityReport
    created_at: datetime
    updated_at: datetime
