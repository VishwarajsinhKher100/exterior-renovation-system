from __future__ import annotations

import math

from app.schemas.quantity import (
    MaterialCategory,
    QuantityCalculationRequest,
    QuantityCalculationResponse,
)


def _round_metric(value: float, digits: int = 4) -> float:
    return round(value, digits)


def calculate_material_quantity(
    request: QuantityCalculationRequest,
) -> QuantityCalculationResponse:
    """Compute base, wastage, and final required quantities with transparent metadata."""
    qty_in = request.area_or_length
    cov = request.coverage
    wastage_pct = request.wastage_percentage
    wastage_factor = wastage_pct / 100.0

    assumptions: list[str] = [
        f"Wastage allowance: {wastage_pct:g}%",
    ]

    if request.material_type == MaterialCategory.PAINT:
        coats = request.coats
        base = (qty_in * coats) / cov
        wastage = base * wastage_factor
        raw_final = base + wastage
        final = float(math.ceil(raw_final)) if request.rounding_mode == "ceil" else raw_final
        unit = "litres"
        formula = "base = (area * coats) / coverage; wastage = base * (wastage_pct / 100); final = base + wastage"
        assumptions.extend([
            f"Coats applied: {coats}",
            f"Coverage rate: {cov:g} sq. ft./litre",
        ])

    elif request.material_type == MaterialCategory.TILES:
        assert request.tile_dimensions is not None
        tile_area = request.tile_dimensions.area_sq_ft
        base = qty_in / tile_area
        wastage = base * wastage_factor
        final = float(math.ceil(base + wastage))
        unit = "tiles"
        formula = "tile_area = width * height; base = area / tile_area; wastage = base * (wastage_pct / 100); final = ceil(base + wastage)"
        assumptions.extend([
            f"Tile dimensions: {request.tile_dimensions.width_ft:g} x {request.tile_dimensions.height_ft:g} ft. ({tile_area:g} sq. ft./tile)",
            "Discrete tile counts are rounded up (ceil) to whole tiles",
        ])

    elif request.material_type in {
        MaterialCategory.STONE_CLADDING,
        MaterialCategory.PANELS,
        MaterialCategory.TEXTURE,
    }:
        base = qty_in / cov
        wastage = base * wastage_factor
        raw_final = base + wastage
        final = float(math.ceil(raw_final)) if request.rounding_mode == "ceil" else raw_final
        unit = "sq. ft."
        formula = "base = area / coverage; wastage = base * (wastage_pct / 100); final = base + wastage"
        assumptions.append(f"Coverage ratio: {cov:g} (1.0 = direct sq. ft. mapping)")

    elif request.material_type == MaterialCategory.RAILINGS:
        effective_length = qty_in + request.allowance_length
        base = effective_length / cov
        wastage = base * wastage_factor
        raw_final = base + wastage
        final = float(math.ceil(raw_final)) if request.rounding_mode == "ceil" else raw_final
        unit = "running ft."
        formula = "effective_length = length + allowance_length; base = effective_length / coverage; wastage = base * (wastage_pct / 100); final = base + wastage"
        assumptions.extend([
            f"Measured horizontal length: {qty_in:g} running ft.",
            f"Additional allowance: {request.allowance_length:g} running ft.",
            f"Rounding mode: {request.rounding_mode}",
        ])

    else:
        raise ValueError(f"Unsupported material_type: {request.material_type}")

    return QuantityCalculationResponse(
        material_type=request.material_type,
        base_quantity=_round_metric(base),
        wastage_quantity=_round_metric(wastage),
        final_required_quantity=_round_metric(final),
        unit=unit,
        formula=formula,
        assumptions=assumptions,
        inputs={
            "area_or_length": qty_in,
            "coverage": cov,
            "wastage_percentage": wastage_pct,
            "coats": request.coats if request.material_type == MaterialCategory.PAINT else None,
            "tile_dimensions": (
                request.tile_dimensions.model_dump()
                if request.tile_dimensions is not None
                else None
            ),
            "allowance_length": (
                request.allowance_length
                if request.material_type == MaterialCategory.RAILINGS
                else None
            ),
            "rounding_mode": request.rounding_mode,
        },
    )
