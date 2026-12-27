from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.estimation import (
    EstimationCalculateRequest,
    EstimationCalculateResponse,
)
from app.services.cost_service import calculate_renovation_estimate, get_saved_estimate

router = APIRouter(prefix="/api/estimation", tags=["estimation"])


@router.post("/calculate", response_model=EstimationCalculateResponse)
def calculate_estimate_endpoint(
    payload: EstimationCalculateRequest,
    db: Session = Depends(get_db),
) -> EstimationCalculateResponse:
    return calculate_renovation_estimate(payload, db=db)


@router.get("/{project_id}", response_model=EstimationCalculateResponse)
def get_project_estimate_endpoint(
    project_id: str,
    design_version: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
) -> EstimationCalculateResponse:
    estimate = get_saved_estimate(db=db, project_id=project_id, design_version=design_version)
    if estimate is None:
        raise HTTPException(status_code=404, detail="Saved estimate not found for project/version")
    return estimate
