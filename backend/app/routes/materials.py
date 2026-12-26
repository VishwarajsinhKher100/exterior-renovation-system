from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.material import Material
from app.schemas.material import (
    DEMO_RATE_DISCLAIMER,
    MaterialCategory,
    MaterialCreate,
    MaterialResponse,
    MaterialUpdate,
)

router = APIRouter(prefix="/api/materials", tags=["materials"])


def _to_response(material: Material) -> MaterialResponse:
    return MaterialResponse(
        material_id=material.id,
        name=material.name,
        category=material.category,
        description=material.description,
        unit=material.unit,
        coverage_per_unit=material.coverage_per_unit,
        material_rate=material.material_rate,
        labour_rate=material.labour_rate,
        wastage_percentage=material.wastage_percentage,
        preview_image=material.preview_image,
        rate_disclaimer=DEMO_RATE_DISCLAIMER,
        created_at=material.created_at,
        updated_at=material.updated_at,
    )


@router.get("", response_model=list[MaterialResponse])
def list_materials(
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[MaterialResponse]:
    query = db.query(Material)

    if category and category.strip().lower() != "all":
        query = query.filter(Material.category == category.strip())

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Material.name.ilike(pattern),
                Material.description.ilike(pattern),
                Material.category.ilike(pattern),
            )
        )

    items = query.order_by(Material.category.asc(), Material.name.asc()).all()
    return [_to_response(m) for m in items]


@router.get("/{material_id}", response_model=MaterialResponse)
def get_material(material_id: str, db: Session = Depends(get_db)) -> MaterialResponse:
    material = db.query(Material).filter(Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material '{material_id}' was not found.",
        )
    return _to_response(material)


@router.post("", response_model=MaterialResponse, status_code=status.HTTP_201_CREATED)
def create_material(
    payload: MaterialCreate,
    db: Session = Depends(get_db),
) -> MaterialResponse:
    material_id = payload.material_id or str(uuid4())
    if db.query(Material.id).filter(Material.id == material_id).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Material '{material_id}' already exists.",
        )

    material = Material(
        id=material_id,
        name=payload.name,
        category=payload.category.value if isinstance(payload.category, MaterialCategory) else payload.category,
        description=payload.description,
        unit=payload.unit,
        coverage_per_unit=payload.coverage_per_unit,
        material_rate=payload.material_rate,
        labour_rate=payload.labour_rate,
        wastage_percentage=payload.wastage_percentage,
        preview_image=payload.preview_image,
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    return _to_response(material)


@router.put("/{material_id}", response_model=MaterialResponse)
def update_material(
    material_id: str,
    payload: MaterialUpdate,
    db: Session = Depends(get_db),
) -> MaterialResponse:
    material = db.query(Material).filter(Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material '{material_id}' was not found.",
        )

    updates = payload.model_dump(exclude_unset=True)
    if "category" in updates and isinstance(updates["category"], MaterialCategory):
        updates["category"] = updates["category"].value

    for field, value in updates.items():
        if value is not None:
            setattr(material, field, value.strip() if isinstance(value, str) else value)

    db.commit()
    db.refresh(material)
    return _to_response(material)
