from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.project import Project
from app.models.region import BuildingRegion
from app.schemas.region import (
    OPENING_REGION_TYPES,
    CandidateMaskPolygon,
    PolygonPoint,
    RegionCreate,
    RegionListResponse,
    RegionResponse,
    RegionSource,
    RegionType,
    RegionUpdate,
    SegmentAssistRequest,
    SegmentAssistResponse,
    compute_normalized_polygon_area,
)
from app.services.mask_service import (
    MaskValidationError,
    delete_region_mask,
    load_region_mask,
    save_region_mask,
)
from app.services.segmentation_service import run_segment_assist

router = APIRouter(prefix="/api/projects", tags=["regions"])


def _resolve_exclusion_flag(
    region_type: RegionType,
    is_opening: bool | None,
    is_exclusion: bool | None,
) -> tuple[bool, bool]:
    if region_type in OPENING_REGION_TYPES:
        return True, True
    opening = bool(is_opening) if is_opening is not None else bool(is_exclusion)
    exclusion = bool(is_exclusion) if is_exclusion is not None else opening
    return opening, exclusion


def _to_response(row: BuildingRegion) -> RegionResponse:
    raw_source = getattr(row, "source", RegionSource.MANUAL.value)
    source = (
        RegionSource(raw_source)
        if raw_source in {s.value for s in RegionSource}
        else RegionSource.MANUAL
    )
    is_exclusion = getattr(row, "is_exclusion", None)
    if is_exclusion is None:
        is_exclusion = row.is_opening

    return RegionResponse(
        region_id=row.id,
        project_id=row.project_id,
        label=row.label,
        region_type=RegionType(row.region_type),
        is_opening=row.is_opening,
        is_exclusion=is_exclusion,
        source=source,
        confidence=getattr(row, "confidence", None),
        polygon_coordinates=[PolygonPoint(**pt) for pt in row.polygon_coordinates],
        estimated_width_m=row.estimated_width_m,
        estimated_height_m=row.estimated_height_m,
        estimated_area_m2=row.estimated_area_m2,
        confirmed=row.confirmed,
        mask_url=f"/api/projects/{row.project_id}/regions/{row.id}/mask",
        mask_width=getattr(row, "mask_width", None),
        mask_height=getattr(row, "mask_height", None),
        mask_sha256=getattr(row, "mask_sha256", None),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _get_project_or_404(db: Session, project_id: str) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project '{project_id}' was not found.",
        )
    return project


def _next_label(db: Session, project_id: str) -> str:
    existing = (
        db.query(BuildingRegion)
        .filter(BuildingRegion.project_id == project_id)
        .all()
    )
    used_nums = set()
    for r in existing:
        if r.label.startswith("R") and r.label[1:].isdigit():
            used_nums.add(int(r.label[1:]))
    n = 1
    while n in used_nums:
        n += 1
    return f"R{n}"


@router.get("/{project_id}/regions", response_model=RegionListResponse)
def list_regions(project_id: str, db: Session = Depends(get_db)) -> RegionListResponse:
    project = _get_project_or_404(db, project_id)
    rows = (
        db.query(BuildingRegion)
        .filter(BuildingRegion.project_id == project_id)
        .order_by(BuildingRegion.created_at.asc())
        .all()
    )

    changed = False
    for row in rows:
        polygon = [PolygonPoint(**pt) for pt in row.polygon_coordinates]
        try:
            _, info = load_region_mask(
                project_id=project_id,
                region_id=row.id,
                expected_width=project.width,
                expected_height=project.height,
                fallback_polygon=polygon,
                expected_sha256=getattr(row, "mask_sha256", None),
            )
            if info.rebuilt or row.mask_url != info.mask_url:
                row.mask_relative_path = info.relative_path
                row.mask_url = info.mask_url
                if hasattr(row, "mask_width"):
                    row.mask_width = info.width
                if hasattr(row, "mask_height"):
                    row.mask_height = info.height
                if hasattr(row, "mask_sha256"):
                    row.mask_sha256 = info.sha256
                changed = True
        except (FileNotFoundError, MaskValidationError, RuntimeError):
            continue

    if changed:
        db.commit()

    regions = [_to_response(r) for r in rows]
    all_confirmed = len(regions) > 0 and all(r.confirmed for r in regions)
    return RegionListResponse(
        project_id=project_id,
        regions=regions,
        all_confirmed=all_confirmed,
    )


@router.post(
    "/{project_id}/regions",
    response_model=RegionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_region(
    project_id: str,
    payload: RegionCreate,
    db: Session = Depends(get_db),
) -> RegionResponse:
    project = _get_project_or_404(db, project_id)
    region_id = str(uuid4())
    label = (payload.label or _next_label(db, project_id)).strip()
    is_opening, is_exclusion = _resolve_exclusion_flag(
        payload.region_type,
        payload.is_opening,
        getattr(payload, "is_exclusion", None),
    )

    try:
        mask_info = save_region_mask(
            project_id=project_id,
            region_id=region_id,
            polygon=payload.polygon_coordinates,
            image_width=project.width,
            image_height=project.height,
        )
    except MaskValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    row = BuildingRegion(
        id=region_id,
        project_id=project_id,
        label=label,
        region_type=payload.region_type.value,
        is_opening=is_opening,
        source=(payload.source or RegionSource.MANUAL).value,
        confidence=payload.confidence,
        polygon_coordinates=[pt.model_dump() for pt in payload.polygon_coordinates],
        estimated_width_m=payload.estimated_width_m,
        estimated_height_m=payload.estimated_height_m,
        estimated_area_m2=payload.estimated_area_m2,
        confirmed=payload.confirmed,
        mask_relative_path=mask_info.relative_path,
        mask_url=mask_info.mask_url,
    )
    if hasattr(row, "is_exclusion"):
        row.is_exclusion = is_exclusion
    if hasattr(row, "mask_width"):
        row.mask_width = mask_info.width
    if hasattr(row, "mask_height"):
        row.mask_height = mask_info.height
    if hasattr(row, "mask_sha256"):
        row.mask_sha256 = mask_info.sha256

    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_response(row)


@router.put("/{project_id}/regions/{region_id}", response_model=RegionResponse)
def update_region(
    project_id: str,
    region_id: str,
    payload: RegionUpdate,
    db: Session = Depends(get_db),
) -> RegionResponse:
    project = _get_project_or_404(db, project_id)
    row = (
        db.query(BuildingRegion)
        .filter(
            BuildingRegion.id == region_id,
            BuildingRegion.project_id == project_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Region '{region_id}' was not found for project '{project_id}'.",
        )

    if payload.label is not None:
        row.label = payload.label.strip()

    next_type = payload.region_type or RegionType(row.region_type)
    row.region_type = next_type.value

    current_exclusion = getattr(row, "is_exclusion", row.is_opening)
    if next_type in OPENING_REGION_TYPES:
        row.is_opening = True
        if hasattr(row, "is_exclusion"):
            row.is_exclusion = True
    else:
        next_opening, next_exclusion = _resolve_exclusion_flag(
            next_type,
            payload.is_opening if payload.is_opening is not None else (
                False if payload.region_type is not None else row.is_opening
            ),
            getattr(payload, "is_exclusion", None)
            if getattr(payload, "is_exclusion", None) is not None
            else (False if payload.region_type is not None else current_exclusion),
        )
        row.is_opening = next_opening
        if hasattr(row, "is_exclusion"):
            row.is_exclusion = next_exclusion

    polygon_changed = False
    if payload.polygon_coordinates is not None:
        if compute_normalized_polygon_area(payload.polygon_coordinates) < 1e-5:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Polygon is degenerate or has zero area.",
            )
        row.polygon_coordinates = [pt.model_dump() for pt in payload.polygon_coordinates]
        polygon_changed = True

    if payload.source is not None:
        row.source = payload.source.value
    if payload.confidence is not None:
        row.confidence = payload.confidence
    if payload.estimated_width_m is not None:
        row.estimated_width_m = payload.estimated_width_m
    if payload.estimated_height_m is not None:
        row.estimated_height_m = payload.estimated_height_m
    if payload.estimated_area_m2 is not None:
        row.estimated_area_m2 = payload.estimated_area_m2
    if payload.confirmed is not None:
        row.confirmed = payload.confirmed

    if polygon_changed:
        try:
            mask_info = save_region_mask(
                project_id=project_id,
                region_id=row.id,
                polygon=[PolygonPoint(**pt) for pt in row.polygon_coordinates],
                image_width=project.width,
                image_height=project.height,
            )
        except MaskValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        row.mask_relative_path = mask_info.relative_path
        row.mask_url = mask_info.mask_url
        if hasattr(row, "mask_width"):
            row.mask_width = mask_info.width
        if hasattr(row, "mask_height"):
            row.mask_height = mask_info.height
        if hasattr(row, "mask_sha256"):
            row.mask_sha256 = mask_info.sha256

    db.commit()
    db.refresh(row)
    return _to_response(row)


@router.get("/{project_id}/regions/{region_id}/mask")
def get_region_mask(
    project_id: str,
    region_id: str,
    db: Session = Depends(get_db),
) -> FileResponse:
    project = _get_project_or_404(db, project_id)
    row = (
        db.query(BuildingRegion)
        .filter(
            BuildingRegion.id == region_id,
            BuildingRegion.project_id == project_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Region '{region_id}' was not found for project '{project_id}'.",
        )

    polygon = [PolygonPoint(**pt) for pt in row.polygon_coordinates]
    try:
        _, info = load_region_mask(
            project_id=project_id,
            region_id=row.id,
            expected_width=project.width,
            expected_height=project.height,
            fallback_polygon=polygon,
            expected_sha256=getattr(row, "mask_sha256", None),
        )
    except (FileNotFoundError, MaskValidationError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    if info.rebuilt or row.mask_url != info.mask_url:
        row.mask_relative_path = info.relative_path
        row.mask_url = info.mask_url
        if hasattr(row, "mask_width"):
            row.mask_width = info.width
        if hasattr(row, "mask_height"):
            row.mask_height = info.height
        if hasattr(row, "mask_sha256"):
            row.mask_sha256 = info.sha256
        db.commit()
        db.refresh(row)

    disk_path = (settings.uploads_dir / info.relative_path).resolve()
    return FileResponse(
        path=disk_path,
        media_type="image/png",
        filename=f"{region_id}.png",
    )


@router.delete(
    "/{project_id}/regions/{region_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_region(
    project_id: str,
    region_id: str,
    db: Session = Depends(get_db),
) -> Response:
    _get_project_or_404(db, project_id)
    row = (
        db.query(BuildingRegion)
        .filter(
            BuildingRegion.id == region_id,
            BuildingRegion.project_id == project_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Region '{region_id}' was not found for project '{project_id}'.",
        )

    delete_region_mask(
        project_id=project_id,
        region_id=row.id,
        relative_path=row.mask_relative_path,
    )
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{project_id}/regions/segment-assist",
    response_model=SegmentAssistResponse,
)
def segment_assist(
    project_id: str,
    payload: SegmentAssistRequest,
    db: Session = Depends(get_db),
) -> SegmentAssistResponse:
    project = _get_project_or_404(db, project_id)
    image_path = (settings.uploads_dir / Path(project.relative_path)).resolve()

    available, status_flag, adapter_name, message, candidates = run_segment_assist(
        project_id=project_id,
        image_path=image_path,
        points=payload.points,
        box=payload.box,
        max_candidates=payload.max_candidates,
    )

    return SegmentAssistResponse(
        project_id=project_id,
        available=available,
        status=status_flag,
        adapter=adapter_name,
        message=message,
        candidates=[CandidateMaskPolygon(**c) for c in candidates],
    )