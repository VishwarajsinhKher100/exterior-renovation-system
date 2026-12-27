# backend/app/routes/reports.py
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db  # match existing session dependency
from app.models.project import Project
from app.models.assignment import DesignVersion, MaterialAssignment
from app.models.material import Material
from app.models.measurement import RegionMeasurement
from app.models.region import BuildingRegion
from app.models.redesign import RedesignedPreview
from app.services.report_service import (
    CostRow,
    MaterialAssignmentRow,
    QuantityRow,
    ReportPayload,
    _d,
    generate_project_report_pdf,
)
from app.services.cost_service import get_saved_estimate
from app.services.measurement_service import build_measurement_summary

router = APIRouter(prefix="/api/projects", tags=["reports"])


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("_")
    return cleaned or "project"


def _resolve_upload_path(relative_path: str | None) -> Path | None:
    if not relative_path:
        return None
    uploads_root = settings.uploads_dir.resolve()
    candidate = (uploads_root / relative_path).resolve()
    if not candidate.is_relative_to(uploads_root):
        return None
    return candidate


def _build_report_payload(db: Session, project: Project, design_version: str | None) -> ReportPayload:
    try:
        version_number = int(str(design_version).strip()) if design_version else int(getattr(project, "active_version", 1))
    except (TypeError, ValueError):
        version_number = int(getattr(project, "active_version", 1))

    version = (
        db.query(DesignVersion)
        .filter(
            DesignVersion.project_id == project.id,
            DesignVersion.version_number == version_number,
        )
        .first()
    )
    if version is None:
        version = (
            db.query(DesignVersion)
            .filter(DesignVersion.project_id == project.id, DesignVersion.is_active.is_(True))
            .first()
        )
    if version is not None:
        version_number = version.version_number
        version_label = version.label
    else:
        version_label = f"v{version_number}"

    original_path = _resolve_upload_path(project.relative_path)
    redesigned_path: Path | None = None
    if version is not None:
        preview = (
            db.query(RedesignedPreview)
            .filter(
                RedesignedPreview.project_id == project.id,
                RedesignedPreview.design_version_id == version.id,
            )
            .order_by(RedesignedPreview.updated_at.desc())
            .first()
        )
        if preview and preview.output_path:
            candidate = Path(preview.output_path)
            redesigned_path = candidate if candidate.is_absolute() and candidate.exists() else None

    assignments: list[MaterialAssignmentRow] = []
    assignment_rows = (
        db.query(MaterialAssignment)
        .filter(MaterialAssignment.project_id == project.id)
        .all()
        if version is None
        else db.query(MaterialAssignment)
        .filter(
            MaterialAssignment.project_id == project.id,
            MaterialAssignment.design_version_id == version.id,
        )
        .all()
    )
    regions = {
        row.id: row
        for row in db.query(BuildingRegion).filter(BuildingRegion.project_id == project.id).all()
    }
    materials = {row.id: row for row in db.query(Material).all()}
    for a in assignment_rows:
        region = regions.get(a.region_id)
        material = materials.get(a.material_id)
        assignments.append(
            MaterialAssignmentRow(
                region_label=getattr(region, "label", None) or f"Region {getattr(a, 'region_id', '')}",
                category=getattr(material, "category", None) or "General",
                material_name=getattr(material, "name", None) or "Assigned Material",
                rate_snapshot=_d(a.saved_material_rate),
                unit=getattr(material, "unit", None) or "",
            )
        )

    areas: dict[str, Any] = {}
    try:
        measurement_summary = build_measurement_summary(db, project.id)
        areas["wall_area"] = _d(measurement_summary.wall_net_area_sq_ft)
        areas["railing_length"] = _d(measurement_summary.railing_running_ft)
        areas["cladding_area"] = _d(measurement_summary.cladding_total_sq_ft)
        for item in measurement_summary.items:
            normalized = (item.region_type or "").strip().lower()
            if "balcony" in normalized:
                areas["balcony_area"] = _d(
                    (areas.get("balcony_area") or _d("0")) + _d(item.area_or_length)
                )
            if "pillar" in normalized or "column" in normalized:
                areas["pillar_area"] = _d(
                    (areas.get("pillar_area") or _d("0")) + _d(item.area_or_length)
                )
    except (LookupError, ValueError):
        areas = {}

    quantities: list[QuantityRow] = []
    costs: list[CostRow] = []
    grand_total = _d("0.00")

    estimate = get_saved_estimate(db, project.id, version_number)
    if estimate is not None:
        for q in estimate.lines:
            quantities.append(
                QuantityRow(
                    item_name=q.material_name,
                    category=q.material_type.value,
                    base_qty=_d(q.base_quantity),
                    wastage_pct=_d(
                        (q.wastage_quantity / q.base_quantity * 100)
                        if q.base_quantity
                        else 0
                    ),
                    wastage_qty=_d(q.wastage_quantity),
                    final_qty=_d(q.required_quantity),
                    unit=q.quantity_unit,
                    coverage_note=q.formula,
                    coats=None,
                )
            )
        for c in estimate.category_totals:
            mat_c = _d(c.material_cost)
            lab_c = _d(c.labour_cost)
            tot_c = _d(c.total_cost)
            costs.append(
                CostRow(
                    category=c.category.value,
                    material_cost=mat_c,
                    labour_cost=lab_c,
                    total_cost=tot_c,
                )
            )
        grand_total = _d(estimate.grand_total)

    return ReportPayload(
        project_id=project.id,
        project_name=project.name,
        design_version=version_label,
        original_image_path=original_path,
        redesigned_image_path=redesigned_path,
        assignments=assignments,
        areas=areas,
        quantities=quantities,
        costs=costs,
        grand_total=grand_total,
    )


@router.get("/{project_id}/report")
def download_project_report(
    project_id: str,
    design_version: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> FileResponse:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    payload = _build_report_payload(db, project, design_version)

    safe_proj = _safe_filename(project.name)
    ver_suffix = f"_{_safe_filename(design_version)}" if design_version else ""
    filename = f"{safe_proj}{ver_suffix}_renovation_report.pdf"

    project_report_dir = settings.reports_dir / str(project.id)
    output_path = project_report_dir / filename

    generate_project_report_pdf(payload, output_path)

    return FileResponse(
        path=str(output_path),
        media_type="application/pdf",
        filename=filename,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
