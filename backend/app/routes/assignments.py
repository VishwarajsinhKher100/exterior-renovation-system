from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.assignment import DesignVersion, MaterialAssignment
from app.models.material import Material
from app.models.region import BuildingRegion
from app.schemas.assignment import (
    AssignmentRefreshRequest,
    AssignmentsBundleOut,
    AssignmentUpsertRequest,
    DesignVersionCreate,
    DesignVersionOut,
    MaterialAssignmentOut,
)
from app.services.assignment_service import AssignmentService

router = APIRouter(prefix="/api/projects/{project_id}", tags=["assignments"])


@router.get("/assignments", response_model=AssignmentsBundleOut)
def get_assignments(
    project_id: str,
    version_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    service = AssignmentService(db)
    service._get_project_or_404(project_id)
    active = service.ensure_default_version(project_id)
    target_version = service._resolve_version(project_id, version_id)

    versions = (
        db.query(DesignVersion)
        .filter(DesignVersion.project_id == project_id)
        .order_by(DesignVersion.version_number.asc())
        .all()
    )

    regions = {
        r.id: r
        for r in db.query(BuildingRegion)
        .filter(BuildingRegion.project_id == project_id)
        .all()
    }
    materials = {m.id: m for m in db.query(Material).all()}

    rows = (
        db.query(MaterialAssignment)
        .filter(
            MaterialAssignment.project_id == project_id,
            MaterialAssignment.design_version_id == target_version.id,
        )
        .all()
    )

    count_map: dict[int, int] = {}
    for row in db.query(MaterialAssignment).filter(MaterialAssignment.project_id == project_id).all():
        count_map[row.design_version_id] = count_map.get(row.design_version_id, 0) + 1

    version_outs = [
        DesignVersionOut(
            id=v.id,
            project_id=v.project_id,
            version_number=v.version_number,
            label=v.label,
            is_active=v.is_active,
            assignment_count=count_map.get(v.id, 0),
            created_at=v.created_at,
        )
        for v in versions
    ]

    assignment_outs = [
        MaterialAssignmentOut(
            assignment_id=r.assignment_id,
            project_id=r.project_id,
            design_version_id=r.design_version_id,
            version_number=target_version.version_number,
            region_id=r.region_id,
            region_name=regions[r.region_id].label if r.region_id in regions else f"Region {r.region_id}",
            region_type=getattr(regions.get(r.region_id), "region_type", "wall"),
            material_id=r.material_id,
            material_name=materials[r.material_id].name if r.material_id in materials else f"Material {r.material_id}",
            saved_material_rate=r.saved_material_rate,
            saved_coverage=r.saved_coverage,
            saved_labour_rate=r.saved_labour_rate,
            saved_wastage_percentage=r.saved_wastage_percentage,
            saved_unit=r.saved_unit,
            override_opening_warning=r.override_opening_warning,
            updated_at=r.updated_at,
        )
        for r in rows
    ]

    return AssignmentsBundleOut(
        project_id=project_id,
        active_version_id=active.id,
        versions=version_outs,
        assignments=assignment_outs,
    )


@router.post("/assignments", response_model=MaterialAssignmentOut)
def upsert_assignment(
    project_id: str,
    payload: AssignmentUpsertRequest,
    db: Session = Depends(get_db),
):
    service = AssignmentService(db)
    row = service.upsert_assignment(
        project_id=project_id,
        region_id=payload.region_id,
        material_id=payload.material_id,
        design_version_id=payload.design_version_id,
        allow_opening_override=payload.allow_opening_override,
    )
    version = service._resolve_version(project_id, row.design_version_id)
    region = service._get_region_in_project(project_id, row.region_id)
    material = service._get_material_or_404(row.material_id)

    return MaterialAssignmentOut(
        assignment_id=row.assignment_id,
        project_id=row.project_id,
        design_version_id=row.design_version_id,
        version_number=version.version_number,
        region_id=row.region_id,
        region_name=region.label,
        region_type=getattr(region, "region_type", "wall"),
        material_id=row.material_id,
        material_name=material.name,
        saved_material_rate=row.saved_material_rate,
        saved_coverage=row.saved_coverage,
        saved_labour_rate=row.saved_labour_rate,
        saved_wastage_percentage=row.saved_wastage_percentage,
        saved_unit=row.saved_unit,
        override_opening_warning=row.override_opening_warning,
        updated_at=row.updated_at,
    )


@router.delete("/assignments/{region_id}", status_code=204)
def delete_assignment(
    project_id: str,
    region_id: str,
    version_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    AssignmentService(db).remove_assignment(project_id, region_id, version_id)


@router.post("/assignments/refresh-rates")
def refresh_assignment_rates(
    project_id: str,
    payload: AssignmentRefreshRequest,
    db: Session = Depends(get_db),
):
    refreshed = AssignmentService(db).refresh_rates_from_catalogue(
        project_id=project_id,
        design_version_id=payload.design_version_id,
        region_ids=payload.region_ids,
    )
    return {"project_id": project_id, "refreshed_count": refreshed}


@router.post("/versions", response_model=DesignVersionOut, status_code=201)
def create_version(
    project_id: str,
    payload: DesignVersionCreate,
    db: Session = Depends(get_db),
):
    v = AssignmentService(db).create_version(
        project_id=project_id,
        label=payload.label,
        duplicate_from_version_id=payload.duplicate_from_version_id,
        set_active=payload.set_active,
    )
    return DesignVersionOut(
        id=v.id,
        project_id=v.project_id,
        version_number=v.version_number,
        label=v.label,
        is_active=v.is_active,
        assignment_count=len(v.assignments),
        created_at=v.created_at,
    )


@router.post("/versions/{version_id}/activate", response_model=DesignVersionOut)
def activate_version(project_id: str, version_id: int, db: Session = Depends(get_db)):
    v = AssignmentService(db).activate_version(project_id, version_id)
    return DesignVersionOut(
        id=v.id,
        project_id=v.project_id,
        version_number=v.version_number,
        label=v.label,
        is_active=v.is_active,
        assignment_count=len(v.assignments),
        created_at=v.created_at,
    )
