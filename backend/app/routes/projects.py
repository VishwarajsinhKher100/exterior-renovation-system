from datetime import datetime
from pathlib import Path
import shutil
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.project import Project
from app.models.region import BuildingRegion
from app.schemas.measurement import MeasurementSummaryResponse
from app.schemas.project import (
    ImageDimensions,
    ImageQualityReport,
    ProjectUploadResponse,
    UploadedImageInfo,
    ValidationIssue,
)
from app.services.image_quality import MSG_SUCCESS, MVP_QUALITY_DISCLAIMER
from app.services.image_validation import read_and_validate_upload
from app.services.measurement_service import build_measurement_summary

router = APIRouter(prefix="/api/projects", tags=["projects"])


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)


class ProjectSummaryResponse(BaseModel):
    id: str
    project_id: str
    name: str
    status: str
    preview_url: Optional[str] = None
    regions_count: int = 0
    quality_passed: bool = False
    quality_issues: list[str] = []
    width: Optional[int] = None
    height: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ProjectDetailResponse(ProjectSummaryResponse):
    image_metadata: Optional[UploadedImageInfo] = None
    quality: Optional[ImageQualityReport] = None
    regions: list[dict] = []
    measurements: Optional[MeasurementSummaryResponse] = None


def _resolve_upload_root() -> Path:
    for attr in ("UPLOAD_DIR", "upload_dir", "uploads_dir", "UPLOADS_DIR"):
        val = getattr(settings, attr, None)
        if val:
            return Path(val).resolve()
    return (Path(__file__).resolve().parents[2] / "uploads").resolve()


@router.get("/{project_id}/original-image")
def get_original_image(project_id: str, db: Session = Depends(get_db)) -> FileResponse:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project or not project.relative_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original project image not found",
        )

    upload_root = settings.uploads_dir.resolve()
    image_path = (upload_root / project.relative_path).resolve()
    if not image_path.is_relative_to(upload_root) or not image_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original project image not found",
        )
    return FileResponse(image_path)


def _derive_status(project: Project, regions_count: int) -> str:
    if regions_count > 0:
        return "regions_defined"
    if project.preview_url or project.relative_path:
        return "uploaded"
    return "draft"


def _build_quality_report(project: Project) -> Optional[ImageQualityReport]:
    stored = project.quality_metrics if isinstance(project.quality_metrics, dict) else None
    if not stored and not project.quality_issues and project.width is None:
        return None
    stored = stored or {}
    return ImageQualityReport(
        status=stored.get(
            "status", "warning" if project.quality_issues else "passed"
        ),
        is_valid=stored.get("is_valid", bool(project.quality_passed)),
        width=stored.get("width", project.width),
        height=stored.get("height", project.height),
        metrics=stored.get("metrics", {}),
        warnings=[ValidationIssue(**w) for w in stored.get("warnings", [])],
        errors=[ValidationIssue(**e) for e in stored.get("errors", [])],
        messages=stored.get("messages", project.quality_issues or [MSG_SUCCESS]),
        disclaimer=stored.get("disclaimer", project.disclaimer or MVP_QUALITY_DISCLAIMER),
    )


def _build_image_metadata(project: Project) -> Optional[UploadedImageInfo]:
    if not (project.preview_url or project.relative_path):
        return None
    dims = (
        ImageDimensions(width=project.width, height=project.height)
        if project.width is not None and project.height is not None
        else None
    )
    return UploadedImageInfo(
        filename=project.original_filename,
        stored_filename=project.stored_filename,
        preview_url=project.preview_url,
        mime_type=project.mime_type,
        format=project.image_format,
        file_size_bytes=project.file_size_bytes,
        dimensions=dims,
    )


@router.get("", response_model=list[ProjectSummaryResponse])
def list_projects(db: Session = Depends(get_db)) -> list[ProjectSummaryResponse]:
    projects = db.query(Project).order_by(Project.created_at.desc()).all()
    items: list[ProjectSummaryResponse] = []

    for project in projects:
        regions_count = (
            db.query(BuildingRegion)
            .filter(BuildingRegion.project_id == project.id)
            .count()
        )
        items.append(
            ProjectSummaryResponse(
                id=project.id,
                project_id=project.id,
                name=project.name or "Untitled Renovation",
                status=_derive_status(project, regions_count),
                preview_url=project.preview_url,
                regions_count=regions_count,
                quality_passed=bool(project.quality_passed),
                quality_issues=list(project.quality_issues or []),
                width=project.width,
                height=project.height,
                created_at=project.created_at,
                updated_at=project.updated_at,
            )
        )

    return items


@router.post(
    "",
    response_model=ProjectSummaryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    payload: ProjectCreateRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> ProjectSummaryResponse:
    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Project name is required.",
        )

    project = Project(
        id=str(uuid4()),
        name=clean_name,
        quality_passed=False,
        quality_issues=[],
        quality_metrics={},
        disclaimer=MVP_QUALITY_DISCLAIMER,
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    response.headers["Cache-Control"] = "no-store"
    return ProjectSummaryResponse(
        id=project.id,
        project_id=project.id,
        name=project.name,
        status="draft",
        preview_url=None,
        regions_count=0,
        quality_passed=False,
        quality_issues=[],
        width=None,
        height=None,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.get("/{project_id}", response_model=ProjectDetailResponse)
def get_project(project_id: str, db: Session = Depends(get_db)) -> ProjectDetailResponse:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project '{project_id}' was not found.",
        )

    regions = (
        db.query(BuildingRegion)
        .filter(BuildingRegion.project_id == project.id)
        .all()
    )
    serialized_regions = [
        {
            "id": r.id,
            "project_id": r.project_id,
            "name": r.name,
            "region_type": getattr(r.region_type, "value", r.region_type),
            "polygon": r.polygon,
            "is_opening": bool(r.is_opening),
            "exclude_from_area": bool(r.exclude_from_area),
            "confirmed": bool(r.confirmed),
            "mask_url": getattr(r, "mask_url", None),
        }
        for r in regions
    ]
    measurements = build_measurement_summary(db=db, project_id=project.id)

    return ProjectDetailResponse(
        id=project.id,
        project_id=project.id,
        name=project.name or "Untitled Renovation",
        status=_derive_status(project, len(regions)),
        preview_url=project.preview_url,
        regions_count=len(regions),
        quality_passed=bool(project.quality_passed),
        quality_issues=list(project.quality_issues or []),
        width=project.width,
        height=project.height,
        created_at=project.created_at,
        updated_at=project.updated_at,
        image_metadata=_build_image_metadata(project),
        quality=_build_quality_report(project),
        regions=serialized_regions,
        measurements=measurements,
    )


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, db: Session = Depends(get_db)) -> None:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project '{project_id}' was not found.",
        )

    regions = (
        db.query(BuildingRegion)
        .filter(BuildingRegion.project_id == project_id)
        .all()
    )
    upload_root = _resolve_upload_root()
    masks_root = (upload_root / "masks" / project_id).resolve()

    if masks_root.exists() and upload_root in masks_root.parents:
        shutil.rmtree(masks_root, ignore_errors=True)

    for region in regions:
        for legacy in (
            upload_root / "masks" / f"{region.id}.png",
            upload_root / "masks" / f"mask_{region.id}.png",
        ):
            if legacy.exists():
                legacy.unlink(missing_ok=True)
        db.delete(region)

    project_dir = (upload_root / project_id).resolve()
    if project_dir.exists() and upload_root in project_dir.parents:
        shutil.rmtree(project_dir, ignore_errors=True)

    db.delete(project)
    db.commit()


@router.post(
    "/upload",
    response_model=ProjectUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_project_image(
    file: UploadFile | None = File(default=None),
    project_id: str | None = Form(default=None),
    project_name: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> ProjectUploadResponse:
    existing_project: Project | None = None
    if project_id:
        existing_project = db.query(Project).filter(Project.id == project_id).first()
        if existing_project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Project '{project_id}' was not found.",
            )

    target_project_id = existing_project.id if existing_project else str(uuid4())
    validated = await read_and_validate_upload(file=file, project_id=target_project_id)
    quality_dict = validated.quality.to_dict()

    if existing_project:
        project = existing_project
        if project_name:
            project.name = project_name.strip()
    else:
        project = Project(
            id=target_project_id,
            name=(project_name or "Untitled Renovation").strip(),
        )
        db.add(project)

    project.original_filename = validated.original_filename
    project.stored_filename = validated.stored_filename
    project.relative_path = validated.relative_path
    project.preview_url = validated.preview_url
    project.mime_type = validated.mime_type
    project.image_format = validated.image_format
    project.file_size_bytes = validated.file_size_bytes
    project.width = validated.width
    project.height = validated.height
    project.quality_passed = validated.quality.is_valid and validated.quality.status != "failed"
    project.quality_issues = [w.message for w in validated.quality.warnings]
    project.quality_metrics = quality_dict
    project.disclaimer = validated.quality.disclaimer or MVP_QUALITY_DISCLAIMER

    db.commit()
    db.refresh(project)

    stored_report = project.quality_metrics if isinstance(project.quality_metrics, dict) else {}
    quality_report = ImageQualityReport(
        status=stored_report.get(
            "status", "warning" if project.quality_issues else "passed"
        ),
        is_valid=stored_report.get("is_valid", True),
        width=stored_report.get("width", project.width),
        height=stored_report.get("height", project.height),
        metrics=stored_report.get("metrics", {}),
        warnings=[ValidationIssue(**w) for w in stored_report.get("warnings", [])],
        errors=[ValidationIssue(**e) for e in stored_report.get("errors", [])],
        messages=stored_report.get("messages", project.quality_issues or [MSG_SUCCESS]),
        disclaimer=stored_report.get("disclaimer", project.disclaimer),
    )

    return ProjectUploadResponse(
        project_id=project.id,
        project_name=project.name,
        image_metadata=UploadedImageInfo(
            filename=project.original_filename,
            stored_filename=project.stored_filename,
            preview_url=project.preview_url,
            mime_type=project.mime_type,
            format=project.image_format,
            file_size_bytes=project.file_size_bytes,
            dimensions=ImageDimensions(width=project.width, height=project.height),
        ),
        quality=quality_report,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )
