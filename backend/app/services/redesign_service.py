from pathlib import Path
from uuid import uuid4
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.assignment import DesignVersion, MaterialAssignment
from app.models.material import Material
from app.models.project import Project
from app.models.redesign import RedesignedPreview
from app.models.region import BuildingRegion
from app.schemas.redesign import AssignedMaterialSummary, RedesignRequest
from app.services.ai_inpainting_adapter import (
    AIProviderError,
    BaseInpaintingAdapter,
    HttpInpaintingAdapter,
    build_geometry_preserving_prompt,
)
from app.services.overlay_renderer import OPENING_TYPES, render_mask_overlay

GENERATED_ROOT = settings.generated_dir


class RedesignService:
    def __init__(self, db: Session, ai_adapter: BaseInpaintingAdapter | None = None):
        self.db = db
        self.ai_adapter = ai_adapter or HttpInpaintingAdapter()

    def _resolve_version(self, project_id: str, design_version: int | None, version_id: int | None) -> DesignVersion:
        q = self.db.query(DesignVersion).filter(DesignVersion.project_id == project_id)
        if version_id is not None:
            v = q.filter(DesignVersion.id == version_id).first()
        elif design_version is not None:
            v = q.filter(DesignVersion.version_number == design_version).first()
        else:
            v = q.filter(DesignVersion.is_active.is_(True)).first() or q.order_by(DesignVersion.version_number.asc()).first()
        if not v:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Design version not found")
        return v

    def _build_region_items(self, project_id: str, version_id: int):
        regions = self.db.query(BuildingRegion).filter(BuildingRegion.project_id == project_id).all()
        assignments = {
            a.region_id: a
            for a in self.db.query(MaterialAssignment)
            .filter(
                MaterialAssignment.project_id == project_id,
                MaterialAssignment.design_version_id == version_id,
            )
            .all()
        }
        materials = {m.id: m for m in self.db.query(Material).all()}

        items = []
        summaries = []
        for r in regions:
            a = assignments.get(r.id)
            mat = materials.get(a.material_id) if a else None
            r_type = (getattr(r, "region_type", "") or "").lower()
            is_opening = r_type in OPENING_TYPES
            items.append(
                {
                    "region_id": r.id,
                    "region_name": r.label,
                    "region_type": r_type,
                    "mask_path": str((settings.uploads_dir / r.mask_relative_path).resolve()),
                    "material": mat,
                }
            )
            if mat:
                summaries.append(
                    AssignedMaterialSummary(
                        region_id=r.id,
                        region_name=r.label,
                        region_type=r_type,
                        material_id=mat.id,
                        material_name=mat.name,
                        excluded_opening=is_opening,
                    )
                )
        return items, summaries

    def generate_redesign(self, project_id: str, payload: RedesignRequest) -> tuple[RedesignedPreview, str, list[AssignedMaterialSummary]]:
        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

        original_path = (
            str((settings.uploads_dir / project.relative_path).resolve())
            if project.relative_path
            else None
        )
        if not original_path or not Path(original_path).exists():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Original project image not found")

        version = self._resolve_version(project_id, payload.design_version, payload.design_version_id)
        region_items, summaries = self._build_region_items(project_id, version.id)

        out_dir = GENERATED_ROOT / f"project_{project_id}" / f"v{version.version_number}"
        overlay_file = out_dir / "overlay.png"
        ai_file = out_dir / "ai_inpainting.png"

        executed_mode = "overlay"
        status_val = "completed"
        fallback_used = False
        warning_parts: list[str] = []
        prompt_used: str | None = None

        if payload.mode in ("ai_inpainting", "auto"):
            prompt_used = build_geometry_preserving_prompt(region_items, payload.prompt_override)
            try:
                self.ai_adapter.generate(
                    original_image_path=Path(original_path),
                    combined_mask_path=None,
                    output_image_path=ai_file,
                    prompt=prompt_used,
                    strength=payload.ai_strength,
                )
                executed_mode = "ai_inpainting"
                output_path = ai_file
            except AIProviderError as exc:
                if payload.mode == "ai_inpainting" and not payload.allow_fallback_to_overlay:
                    raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
                fallback_used = True
                status_val = "fallback"
                warning_parts.append(f"AI inpainting unavailable ({exc}); fell back to mask overlay.")
                output_path, overlay_warnings = render_mask_overlay(
                    original_path, str(overlay_file), region_items, payload.blend_strength
                )
                warning_parts.extend(overlay_warnings)
        else:
            output_path, overlay_warnings = render_mask_overlay(
                original_path, str(overlay_file), region_items, payload.blend_strength
            )
            warning_parts.extend(overlay_warnings)

        output_url = (
            f"/generated/project_{project_id}/v{version.version_number}/"
            f"{output_path.name}?v={uuid4().hex}"
        )
        original_url = f"/api/projects/{project_id}/original-image"

        preview = (
            self.db.query(RedesignedPreview)
            .filter(
                RedesignedPreview.project_id == project_id,
                RedesignedPreview.design_version_id == version.id,
                RedesignedPreview.mode == executed_mode,
            )
            .first()
        )
        warning_msg = " ".join(warning_parts) if warning_parts else None

        if preview is None:
            preview = RedesignedPreview(
                project_id=project_id,
                design_version_id=version.id,
                requested_mode=payload.mode,
                mode=executed_mode,
                status=status_val,
                output_path=str(output_path),
                output_url=output_url,
                blend_strength=payload.blend_strength,
                prompt_used=prompt_used,
                fallback_used=fallback_used,
                warning_message=warning_msg,
            )
            self.db.add(preview)
        else:
            preview.requested_mode = payload.mode
            preview.status = status_val
            preview.output_path = str(output_path)
            preview.output_url = output_url
            preview.blend_strength = payload.blend_strength
            preview.prompt_used = prompt_used
            preview.fallback_used = fallback_used
            preview.warning_message = warning_msg

        self.db.commit()
        self.db.refresh(preview)
        return preview, original_url, summaries