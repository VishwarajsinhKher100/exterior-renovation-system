from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.measurement import MeasurementBatchRequest, MeasurementSummaryResponse
from app.services.measurement_service import build_measurement_summary, upsert_project_measurements

router = APIRouter(prefix="/api/projects", tags=["measurements"])


@router.post(
    "/{project_id}/measurements",
    response_model=MeasurementSummaryResponse,
    status_code=status.HTTP_200_OK,
)
def save_project_measurements(
    project_id: str,
    payload: MeasurementBatchRequest,
    db: Session = Depends(get_db),
) -> MeasurementSummaryResponse:
    try:
        return upsert_project_measurements(db=db, project_id=project_id, payload=payload)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


@router.get(
    "/{project_id}/measurements",
    response_model=MeasurementSummaryResponse,
)
def get_project_measurements(
    project_id: str,
    db: Session = Depends(get_db),
) -> MeasurementSummaryResponse:
    return build_measurement_summary(db=db, project_id=project_id)
