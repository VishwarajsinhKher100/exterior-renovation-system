from collections import defaultdict
from sqlalchemy.orm import Session

from app.models.assignment import DesignVersion, MaterialAssignment
from app.models.measurement import RegionMeasurement
from app.models.project import Project
from app.models.region import BuildingRegion
from app.schemas.measurement import (
    CategorySummary,
    MeasurementBatchRequest,
    MeasurementSummaryResponse,
    RegionMeasurementInput,
    RegionMeasurementResponse,
)

ESTIMATE_DISCLAIMER = (
    "Approximate pre-construction surface area estimate only. Not a certified architectural "
    "or structural survey; verify on-site dimensions before ordering materials."
)

LINEAR_TYPES = {"glass railing", "metal railing", "railing", "gate area", "roof edge"}
WALL_TYPES = {"main wall", "parapet wall", "wall", "exterior wall"}
PILLAR_TYPES = {"pillar", "column"}
BALCONY_TYPES = {"balcony", "balcony wall"}


def _normalize_type(region_type: str) -> str:
    return region_type.strip().lower()


def _resolve_dimensions(
    item: RegionMeasurementInput,
    feet_per_pixel: float | None,
    warnings: list[str],
) -> tuple[float | None, float | None, float | None]:
    width = item.width
    height = item.height
    depth = item.depth

    if item.measurement_method == "reference_based" and feet_per_pixel is None:
        raise ValueError(
            f"reference_scale is required for reference_based measurement on region_id={item.region_id}"
        )

    if item.measurement_method in {"reference_based", "assumption_based"} and feet_per_pixel is not None:
        scaled_dimension = False
        if width is None and item.pixel_width is not None:
            width = round(item.pixel_width * feet_per_pixel, 3)
            scaled_dimension = True
        if height is None and item.pixel_height is not None:
            height = round(item.pixel_height * feet_per_pixel, 3)
            scaled_dimension = True
        if item.measurement_method == "reference_based":
            warnings.append(
                f"Region #{item.region_id} ({item.region_type}) uses pixel scaling "
                f"({feet_per_pixel:.4f} ft/px); perspective distortion or depth offsets can skew results."
            )
        elif scaled_dimension:
            warnings.append(
                f"Region #{item.region_id} ({item.region_type}) dimensions are estimated from its image "
                f"bounds using an assumed scale of {feet_per_pixel:.4f} ft/px."
            )

    return width, height, depth


def _compute_region_value(
    item: RegionMeasurementInput,
    region_map: dict[str, BuildingRegion],
    feet_per_pixel: float | None,
    warnings: list[str],
) -> tuple[float | None, float | None, float | None, float, float, str]:
    norm_type = _normalize_type(item.region_type)
    width, height, depth = _resolve_dimensions(item, feet_per_pixel, warnings)

    # Opening deductions: explicit value + any referenced opening regions (e.g., windows/doors)
    linked_openings_area = 0.0
    for oid in item.opening_region_ids:
        open_reg = region_map.get(oid)
        if open_reg is None:
            raise ValueError(f"Referenced opening region_id={oid} does not exist in project")
        opening_area_m2 = getattr(open_reg, "estimated_area_m2", None)
        if opening_area_m2 is None:
            raise ValueError(
                f"Opening region_id={oid} has no estimated area; enter its area in openings_deducted instead."
            )
        linked_openings_area += float(opening_area_m2) * 10.7639104167

    total_openings = round(item.openings_deducted + linked_openings_area, 3)

    if item.area_or_length_override is not None:
        return width, height, depth, total_openings, round(item.area_or_length_override, 3), item.unit

    if norm_type in LINEAR_TYPES:
        if item.pixel_length is not None and feet_per_pixel is not None:
            length = item.pixel_length * feet_per_pixel
        elif width is not None:
            length = width
        else:
            raise ValueError(f"Linear region #{item.region_id} requires width or pixel_length")
        return width, height, depth, 0.0, round(max(0.0, length), 3), "running ft."

    if norm_type in PILLAR_TYPES:
        if height is None or width is None:
            raise ValueError(f"Pillar region #{item.region_id} requires width and height")
        sides = item.exposed_sides if item.exposed_sides is not None else 4
        if sides == 4 and depth is not None and depth > 0:
            perimeter = 2.0 * (width + depth)
        elif sides == 4:
            perimeter = 4.0 * width
            warnings.append(
                f"Pillar #{item.region_id} assumed square perimeter (4 * width); provide depth if rectangular."
            )
        else:
            # Exposed sides run (e.g., 2 adjacent faces = width + depth/width, 3 faces, etc.)
            side_span = depth if (depth is not None and depth > 0) else width
            perimeter = sides * 0.5 * (width + side_span) if sides == 2 else sides * width
            warnings.append(
                f"Pillar #{item.region_id} uses partial exposed perimeter ({sides} sides) rather than full wrap."
            )
        area = max(0.0, perimeter * height - total_openings)
        return width, height, depth, total_openings, round(area, 3), "sq. ft."

    # Walls, Parapet Walls, Balcony walls, and general exterior surfaces
    if width is None or height is None:
        raise ValueError(f"Surface region #{item.region_id} requires width and height")
    gross_area = width * height
    net_area = max(0.0, gross_area - total_openings)
    if norm_type in BALCONY_TYPES and depth:
        warnings.append(
            f"Balcony #{item.region_id} has depth={depth} ft; verify whether soffit/floor slab is included separately."
        )
    return width, height, depth, total_openings, round(net_area, 3), "sq. ft."


def upsert_project_measurements(
    db: Session,
    project_id: str,
    payload: MeasurementBatchRequest,
) -> MeasurementSummaryResponse:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise LookupError(f"Project {project_id} not found")

    regions = db.query(BuildingRegion).filter(BuildingRegion.project_id == project_id).all()
    region_map = {r.id: r for r in regions}

    feet_per_pixel = payload.reference_scale.feet_per_pixel if payload.reference_scale else None
    warnings: list[str] = []
    if payload.reference_scale:
        if payload.reference_scale.is_assumption:
            warnings.append(
                f"Reference scale '{payload.reference_scale.reference_label}' is marked as an assumption."
            )
        warnings.append(payload.reference_scale.plane_note)

    persisted: list[RegionMeasurement] = []
    per_item_warnings: dict[str, list[str]] = defaultdict(list)

    for item in payload.items:
        if item.region_id not in region_map:
            raise LookupError(f"Region {item.region_id} does not belong to project {project_id}")
        region = region_map[item.region_id]
        if getattr(region, "is_opening", False) or getattr(region, "is_exclusion", False):
            raise ValueError(f"Region {item.region_id} is an opening/exclusion and cannot be billed as a surface")

        item_warns: list[str] = []
        width, height, depth, openings_deducted, value, unit = _compute_region_value(
            item, region_map, feet_per_pixel, item_warns
        )
        warnings.extend(item_warns)
        per_item_warnings[item.region_id].extend(item_warns)

        record = (
            db.query(RegionMeasurement)
            .filter(
                RegionMeasurement.project_id == project_id,
                RegionMeasurement.region_id == item.region_id,
            )
            .first()
        )
        if record is None:
            record = RegionMeasurement(project_id=project_id, region_id=item.region_id)
            db.add(record)

        record.region_type = item.region_type
        record.measurement_method = item.measurement_method
        record.width = width
        record.height = height
        record.depth = depth
        record.exposed_sides = item.exposed_sides
        record.openings_deducted = openings_deducted
        record.area_or_length = value
        record.unit = unit
        record.reference_or_assumption_note = item.reference_or_assumption_note
        record.confirmed = item.confirmed
        persisted.append(record)

    db.commit()
    for rec in persisted:
        db.refresh(rec)

    return build_measurement_summary(
        db=db,
        project_id=project_id,
        feet_per_pixel=feet_per_pixel,
        extra_warnings=warnings,
        per_item_warnings=per_item_warnings,
    )


def build_measurement_summary(
    db: Session,
    project_id: str,
    feet_per_pixel: float | None = None,
    extra_warnings: list[str] | None = None,
    per_item_warnings: dict[str, list[str]] | None = None,
) -> MeasurementSummaryResponse:
    records = (
        db.query(RegionMeasurement)
        .filter(RegionMeasurement.project_id == project_id)
        .order_by(RegionMeasurement.region_id.asc())
        .all()
    )
    regions = {
        r.id: r
        for r in db.query(BuildingRegion).filter(BuildingRegion.project_id == project_id).all()
    }

    # Deduplicate cladding totals across shared/overlapping region assignments in active version
    active_version = (
        db.query(DesignVersion)
        .filter(
            DesignVersion.project_id == project_id,
            DesignVersion.is_active.is_(True),
        )
        .first()
    )
    assigned_region_ids: set[str] = set()
    raw_assignment_rows = 0

    if active_version is not None:
        assignments = (
            db.query(MaterialAssignment)
            .filter(
                MaterialAssignment.project_id == project_id,
                MaterialAssignment.design_version_id == active_version.id,
            )
            .all()
        )
        for a in assignments:
            raw_assignment_rows += 1
            assigned_region_ids.add(a.region_id)

    measurement_by_region = {m.region_id: m for m in records}
    category_totals: dict[tuple[str, str], float] = defaultdict(float)
    category_regions: dict[tuple[str, str], set[str]] = defaultdict(set)

    items_out: list[RegionMeasurementResponse] = []
    wall_net_area = 0.0
    railing_running_ft = 0.0

    for m in records:
        reg = regions.get(m.region_id)
        norm_type = _normalize_type(m.region_type)
        if m.unit == "running ft." or norm_type in LINEAR_TYPES:
            railing_running_ft += m.area_or_length
        elif norm_type in WALL_TYPES:
            wall_net_area += m.area_or_length

        cat_key = (norm_type, m.unit)
        category_totals[cat_key] += m.area_or_length
        category_regions[cat_key].add(m.region_id)

        items_out.append(
            RegionMeasurementResponse(
                id=m.id,
                project_id=m.project_id,
                region_id=m.region_id,
                region_label=getattr(reg, "label", None),
                region_type=m.region_type,
                measurement_method=m.measurement_method,  # type: ignore[arg-type]
                width=m.width,
                height=m.height,
                depth=m.depth,
                exposed_sides=m.exposed_sides,
                openings_deducted=m.openings_deducted,
                area_or_length=m.area_or_length,
                unit=m.unit,  # type: ignore[arg-type]
                reference_or_assumption_note=m.reference_or_assumption_note,
                confirmed=m.confirmed,
                warnings=(per_item_warnings or {}).get(m.region_id, []),
                updated_at=m.updated_at,
            )
        )

    # Deduplicated cladding total: each measured region counted once even if multi-assigned
    dedup_region_ids = assigned_region_ids if assigned_region_ids else set(measurement_by_region.keys())
    cladding_total = round(
        sum(
            measurement_by_region[rid].area_or_length
            for rid in dedup_region_ids
            if rid in measurement_by_region and measurement_by_region[rid].unit == "sq. ft."
        ),
        3,
    )

    by_category = [
        CategorySummary(
            category=cat,
            unit=unit,  # type: ignore[arg-type]
            total=round(total, 3),
            region_count=len(category_regions[(cat, unit)]),
            deduplicated_from_count=max(0, raw_assignment_rows - len(assigned_region_ids)),
        )
        for (cat, unit), total in sorted(category_totals.items())
    ]

    warnings = list(dict.fromkeys(extra_warnings or []))
    if any(m.measurement_method == "assumption_based" for m in records):
        warnings.append("One or more regions still rely on default assumptions rather than measured dimensions.")

    return MeasurementSummaryResponse(
        project_id=project_id,
        feet_per_pixel=feet_per_pixel,
        disclaimer=ESTIMATE_DISCLAIMER,
        warnings=warnings,
        items=items_out,
        by_category=by_category,
        cladding_total_sq_ft=cladding_total,
        wall_net_area_sq_ft=round(wall_net_area, 3),
        railing_running_ft=round(railing_running_ft, 3),
    )
