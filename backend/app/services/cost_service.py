from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.estimate import Estimate
from app.schemas.estimation import (
    CategoryTotalBreakdown,
    EstimationCalculateRequest,
    EstimationCalculateResponse,
    EstimationLineBreakdown,
    EstimationLineInput,
    EstimationLineOverride,
    LabourMethod,
    RateSnapshotMetadata,
)
from app.schemas.quantity import MaterialCategory, QuantityCalculationRequest
from app.services.quantity_service import calculate_material_quantity


def _round_inr(value: float) -> float:
    return round(value, 2)


def _match_override(
    line: EstimationLineInput,
    overrides: list[EstimationLineOverride],
) -> EstimationLineOverride | None:
    if line.region_id is not None:
        for ov in overrides:
            if ov.region_id is not None and str(ov.region_id) == str(line.region_id):
                return ov
    for ov in overrides:
        if ov.building_section and ov.building_section.strip().lower() == line.building_section.strip().lower():
            return ov
    return None


def _apply_override(
    line: EstimationLineInput,
    ov: EstimationLineOverride | None,
) -> tuple[EstimationLineInput, bool]:
    if ov is None:
        return line, False

    assumptions = line.quantity_assumptions
    if ov.quantity_assumptions is not None:
        assumptions = ov.quantity_assumptions

    updated = line.model_copy(
        update={
            "material_rate": ov.material_rate if ov.material_rate is not None else line.material_rate,
            "labour_rate": ov.labour_rate if ov.labour_rate is not None else line.labour_rate,
            "labour_method": ov.labour_method if ov.labour_method is not None else line.labour_method,
            "coverage": ov.coverage if ov.coverage is not None else line.coverage,
            "wastage_percentage": (
                ov.wastage_percentage if ov.wastage_percentage is not None else line.wastage_percentage
            ),
            "coats": ov.coats if ov.coats is not None else line.coats,
            "tile_dimensions": (
                ov.tile_dimensions if ov.tile_dimensions is not None else line.tile_dimensions
            ),
            "quantity_assumptions": assumptions,
        }
    )
    return updated, True


def calculate_renovation_estimate(
    request: EstimationCalculateRequest,
    db: Session | None = None,
) -> EstimationCalculateResponse:
    line_breakdowns: list[EstimationLineBreakdown] = []
    cat_material: dict[MaterialCategory, float] = defaultdict(float)
    cat_labour: dict[MaterialCategory, float] = defaultdict(float)
    cat_total: dict[MaterialCategory, float] = defaultdict(float)
    cat_counts: dict[MaterialCategory, int] = defaultdict(int)
    overrides_applied = 0

    for raw_line in request.lines:
        ov = _match_override(raw_line, request.overrides)
        line, applied = _apply_override(raw_line, ov)
        if applied:
            overrides_applied += 1

        qty_req = QuantityCalculationRequest(
            material_type=line.material_type,
            area_or_length=line.area_or_length,
            coverage=line.coverage,
            wastage_percentage=line.wastage_percentage,
            coats=line.coats,
            tile_dimensions=line.tile_dimensions,
            allowance_length=line.quantity_assumptions.allowance_length,
            rounding_mode=line.quantity_assumptions.rounding_mode,
        )
        qty_res = calculate_material_quantity(qty_req)

        required_qty = qty_res.final_required_quantity
        material_cost = required_qty * line.material_rate

        if line.labour_method == LabourMethod.AREA:
            labour_basis = line.area_or_length
            labour_formula = "labour = area_or_length * labour_rate (Method A)"
        else:
            labour_basis = required_qty
            labour_formula = "labour = required_quantity * labour_rate (Method B)"

        labour_cost = labour_basis * line.labour_rate
        total_cost = material_cost + labour_cost

        unit_label = "running ft." if line.is_linear or line.material_type == MaterialCategory.RAILINGS else "sq. ft."

        line_assumptions = list(qty_res.assumptions)
        line_assumptions.append(f"Labour method: {line.labour_method.value}")
        if applied:
            line_assumptions.append("Per-line override applied")

        line_breakdowns.append(
            EstimationLineBreakdown(
                region_id=line.region_id,
                building_section=line.building_section,
                material_name=line.material_name,
                material_type=line.material_type,
                area_or_length=line.area_or_length,
                unit_label=unit_label,
                base_quantity=qty_res.base_quantity,
                wastage_quantity=qty_res.wastage_quantity,
                required_quantity=required_qty,
                quantity_unit=qty_res.unit,
                material_rate=_round_inr(line.material_rate),
                material_cost=_round_inr(material_cost),
                labour_method=line.labour_method,
                labour_rate=_round_inr(line.labour_rate),
                labour_cost=_round_inr(labour_cost),
                total_cost=_round_inr(total_cost),
                formula=f"{qty_res.formula}; material = required_quantity * material_rate; {labour_formula}",
                assumptions=line_assumptions,
            )
        )

        cat_material[line.material_type] += material_cost
        cat_labour[line.material_type] += labour_cost
        cat_total[line.material_type] += total_cost
        cat_counts[line.material_type] += 1

    category_totals = [
        CategoryTotalBreakdown(
            category=category,
            material_cost=_round_inr(cat_material[category]),
            labour_cost=_round_inr(cat_labour[category]),
            total_cost=_round_inr(cat_total[category]),
            line_count=cat_counts[category],
        )
        for category in sorted(cat_total.keys(), key=lambda c: c.value)
    ]

    total_material_cost = _round_inr(sum(cat_material.values()))
    total_labour_cost = _round_inr(sum(cat_labour.values()))
    grand_total = _round_inr(sum(cat_total.values()))
    now = datetime.now(timezone.utc)

    snapshot = RateSnapshotMetadata(
        currency="INR",
        symbol="₹",
        disclaimer=(
            "Rates are configurable sample values for planning purposes, not verified contractor quotations."
        ),
        overrides_applied=overrides_applied,
        calculated_at=now,
    )

    estimate_id: int | None = None
    saved = False

    if request.save and request.project_id and db is not None:
        existing = (
            db.query(Estimate)
            .filter(
                Estimate.project_id == request.project_id,
                Estimate.design_version_number == request.design_version,
            )
            .first()
        )
        payload_lines = [item.model_dump(mode="json") for item in line_breakdowns]
        payload_cats = [item.model_dump(mode="json") for item in category_totals]
        assumptions_list = [
            "Material cost = required_quantity * material_rate",
            "Labour cost supports Method A (area * labour_rate) and Method B (required_quantity * labour_rate)",
            snapshot.disclaimer,
        ]
        rate_snapshot_dict = snapshot.model_dump(mode="json")

        if existing is None:
            record = Estimate(
                project_id=request.project_id,
                design_version_number=request.design_version,
                currency="INR",
                total_material_cost=total_material_cost,
                total_labour_cost=total_labour_cost,
                grand_total=grand_total,
                line_items=payload_lines,
                category_totals=payload_cats,
                assumptions=assumptions_list,
                rate_snapshot=rate_snapshot_dict,
            )
            db.add(record)
            db.commit()
            db.refresh(record)
            estimate_id = record.id
        else:
            existing.total_material_cost = total_material_cost
            existing.total_labour_cost = total_labour_cost
            existing.grand_total = grand_total
            existing.line_items = payload_lines
            existing.category_totals = payload_cats
            existing.assumptions = assumptions_list
            existing.rate_snapshot = rate_snapshot_dict
            db.commit()
            db.refresh(existing)
            estimate_id = existing.id
        saved = True

    return EstimationCalculateResponse(
        estimate_id=estimate_id,
        project_id=request.project_id,
        design_version=request.design_version,
        saved=saved,
        lines=line_breakdowns,
        category_totals=category_totals,
        total_material_cost=total_material_cost,
        total_labour_cost=total_labour_cost,
        grand_total=grand_total,
        assumptions=[
            "Material cost = required_quantity * material_rate",
            "Labour cost supports Method A (area * labour_rate) and Method B (required_quantity * labour_rate)",
            snapshot.disclaimer,
        ],
        rate_snapshot=snapshot,
    )


def get_saved_estimate(
    db: Session,
    project_id: str,
    design_version: int = 1,
) -> EstimationCalculateResponse | None:
    record = (
        db.query(Estimate)
        .filter(
            Estimate.project_id == project_id,
            Estimate.design_version_number == design_version,
        )
        .first()
    )
    if record is None:
        return None

    snap_raw = record.rate_snapshot or {}
    snapshot = RateSnapshotMetadata(
        currency=snap_raw.get("currency", "INR"),
        symbol=snap_raw.get("symbol", "₹"),
        disclaimer=snap_raw.get(
            "disclaimer",
            "Rates are configurable sample values for planning purposes, not verified contractor quotations.",
        ),
        overrides_applied=int(snap_raw.get("overrides_applied", 0)),
        calculated_at=record.updated_at or record.created_at,
    )

    return EstimationCalculateResponse(
        estimate_id=record.id,
        project_id=record.project_id,
        design_version=record.design_version_number,
        saved=True,
        lines=[EstimationLineBreakdown(**row) for row in (record.line_items or [])],
        category_totals=[CategoryTotalBreakdown(**row) for row in (record.category_totals or [])],
        total_material_cost=record.total_material_cost,
        total_labour_cost=record.total_labour_cost,
        grand_total=record.grand_total,
        assumptions=list(record.assumptions or []),
        rate_snapshot=snapshot,
    )
