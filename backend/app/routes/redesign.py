from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.redesign import RedesignedPreview
from app.schemas.redesign import RedesignPreviewOut, RedesignRequest
from app.services.redesign_service import RedesignService

router = APIRouter(prefix="/api/projects/{project_id}", tags=["redesign"])


@router.post("/redesign", response_model=RedesignPreviewOut)
def create_redesign(project_id: str, payload: RedesignRequest, db: Session = Depends(get_db)):
    service = RedesignService(db)
    preview, original_url, summaries = service.generate_redesign(project_id, payload)
    version = service._resolve_version(project_id, payload.design_version, payload.design_version_id)
    return RedesignPreviewOut(
        id=preview.id,
        project_id=preview.project_id,
        design_version_id=preview.design_version_id,
        version_number=version.version_number,
        requested_mode=preview.requested_mode,
        mode=preview.mode,
        status=preview.status,
        original_url=original_url,
        output_url=preview.output_url,
        blend_strength=preview.blend_strength,
        fallback_used=preview.fallback_used,
        warning_message=preview.warning_message,
        disclaimer_text=preview.disclaimer_text,
        materials_summary=summaries,
        updated_at=preview.updated_at,
    )


@router.get("/redesign", response_model=RedesignPreviewOut)
def get_redesign(
    project_id: str,
    design_version: int | None = Query(default=None),
    mode: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    service = RedesignService(db)
    version = service._resolve_version(project_id, design_version, None)
    q = db.query(RedesignedPreview).filter(
        RedesignedPreview.project_id == project_id,
        RedesignedPreview.design_version_id == version.id,
    )
    if mode:
        q = q.filter(RedesignedPreview.mode == mode)
    preview = q.order_by(RedesignedPreview.updated_at.desc()).first()
    if not preview:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No redesign preview found")
    _, summaries = service._build_region_items(project_id, version.id)
    return RedesignPreviewOut(
        id=preview.id,
        project_id=preview.project_id,
        design_version_id=preview.design_version_id,
        version_number=version.version_number,
        requested_mode=preview.requested_mode,
        mode=preview.mode,
        status=preview.status,
        original_url=f"/api/projects/{project_id}/original-image",
        output_url=preview.output_url,
        blend_strength=preview.blend_strength,
        fallback_used=preview.fallback_used,
        warning_message=preview.warning_message,
        disclaimer_text=preview.disclaimer_text,
        materials_summary=summaries,
        updated_at=preview.updated_at,
    )
