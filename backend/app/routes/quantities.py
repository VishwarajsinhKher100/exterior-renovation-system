from fastapi import APIRouter

from app.schemas.quantity import (
    QuantityCalculationRequest,
    QuantityCalculationResponse,
)
from app.services.quantity_service import calculate_material_quantity

router = APIRouter(prefix="/api/quantities", tags=["quantities"])


@router.post("/calculate", response_model=QuantityCalculationResponse)
def calculate_quantity_endpoint(
    payload: QuantityCalculationRequest,
) -> QuantityCalculationResponse:
    return calculate_material_quantity(payload)


@router.post("/calculate-batch", response_model=list[QuantityCalculationResponse])
def calculate_quantity_batch_endpoint(
    payload: list[QuantityCalculationRequest],
) -> list[QuantityCalculationResponse]:
    return [calculate_material_quantity(item) for item in payload]
