from uuid import uuid4
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.project import Project
from app.schemas.project import (
    ImageDimensions,
    ImageQualityReport,
    ProjectUploadResponse,
    UploadedImageInfo,
    ValidationIssue,
)
from app.services.image_quality import MSG_SUCCESS, MVP_QUALITY_DISCLAIMER
from app.services.image_validation import read_and_validate_upload

router = APIRouter(prefix="/api/projects", tags=["projects"])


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