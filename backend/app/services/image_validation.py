from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings
from app.services.image_quality import (
    MVP_QUALITY_DISCLAIMER,
    QualityEvaluationResult,
    evaluate_image_quality,
)

ALLOWED_MIME_TYPES = {"image/jpeg", "image/png"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}


@dataclass
class ValidatedUpload:
    original_filename: str
    stored_filename: str
    relative_path: str
    preview_url: str
    mime_type: str
    image_format: str
    file_size_bytes: int
    width: int
    height: int
    quality: QualityEvaluationResult


def _safe_project_dir(project_id: str) -> Path:
    base = settings.uploads_dir.resolve()
    target = (base / project_id).resolve()
    if base not in target.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project identifier.",
        )
    return target


async def read_and_validate_upload(
    file: UploadFile | None,
    project_id: str,
) -> ValidatedUpload:
    if file is None or not file.filename:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="An exterior house image file is required.",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    ext = Path(file.filename).suffix.lower()
    mime = (file.content_type or "").lower()
    if ext not in ALLOWED_EXTENSIONS or mime not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file format. Only JPG, JPEG, and PNG images are allowed.",
        )

    file_size = len(raw_bytes)
    if file_size > settings.max_upload_bytes:
        max_mb = settings.max_upload_bytes / (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {max_mb:.1f} MB.",
        )

    quality = evaluate_image_quality(raw_bytes)
    if not quality.is_valid or quality.normalized_rgb is None:
        primary_code = quality.errors[0].code if quality.errors else "INVALID_IMAGE"
        primary_message = (
            quality.messages[0]
            if quality.messages
            else "Please upload a clear exterior photograph."
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": primary_message,
                "code": primary_code,
                "issues": quality.messages,
                "quality": quality.to_dict(),
            },
        )

    detected_format = (quality.detected_format or "").upper()
    if detected_format not in {"JPEG", "PNG"}:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported image encoding. Only JPEG and PNG are supported.",
        )

    project_dir = _safe_project_dir(project_id)
    project_dir.mkdir(parents=True, exist_ok=True)

    canonical_ext = ".jpg" if detected_format == "JPEG" else ".png"
    stored_filename = f"original_{uuid4().hex}{canonical_ext}"
    original_path = project_dir / stored_filename
    original_path.write_bytes(raw_bytes)

    if settings.save_processing_copy:
        proc_img = quality.normalized_rgb.copy()
        proc_img.thumbnail(
            (settings.processing_max_dimension, settings.processing_max_dimension)
        )
        proc_img.save(
            project_dir / f"processing_{uuid4().hex}.jpg",
            format="JPEG",
            quality=90,
        )

    relative_path = f"{project_id}/{stored_filename}"
    preview_url = f"/uploads/{relative_path}"

    return ValidatedUpload(
        original_filename=Path(file.filename).name,
        stored_filename=stored_filename,
        relative_path=relative_path,
        preview_url=preview_url,
        mime_type="image/jpeg" if detected_format == "JPEG" else "image/png",
        image_format=detected_format,
        file_size_bytes=file_size,
        width=quality.width,
        height=quality.height,
        quality=quality,
    )