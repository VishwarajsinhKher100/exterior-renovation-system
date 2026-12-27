from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.session import Base
from app.models.material import Material  # noqa: F401
from app.models.measurement import RegionMeasurement
from app.models.project import Project
from app.models.region import BuildingRegion
from app.schemas.region import RegionCreate
from app.schemas.measurement import (
    MeasurementBatchRequest,
    RegionMeasurementInput,
)
from app.services.measurement_service import (
    _compute_region_value,
    _resolve_dimensions,
    upsert_project_measurements,
)


@pytest.mark.parametrize("region_type", ["Glass Railing", "Metal Railing"])
def test_region_schema_accepts_railing_types(region_type):
    region = RegionCreate(
        region_type=region_type,
        polygon_coordinates=[
            {"x": 0.1, "y": 0.1},
            {"x": 0.9, "y": 0.1},
            {"x": 0.9, "y": 0.9},
        ],
    )

    assert region.region_type.value == region_type


def test_measurement_schema_accepts_uuid_region_ids_and_rejects_duplicates():
    region_id = "be257d94-50b8-45e0-a7e3-6031e9cabd2e"
    item = {
        "region_id": region_id,
        "region_type": "Main Wall",
        "width": 10,
        "height": 5,
    }

    request = MeasurementBatchRequest(items=[item])
    assert request.items[0].region_id == region_id

    with pytest.raises(ValueError, match="Duplicate measurement entry"):
        MeasurementBatchRequest(items=[item, item])


def test_assumption_based_region_uses_polygon_pixel_bounds_with_reference_scale():
    item = RegionMeasurementInput(
        region_id="region-uuid",
        region_type="Main Wall",
        measurement_method="assumption_based",
        pixel_width=400,
        pixel_height=200,
    )
    warnings = []

    dimensions = _resolve_dimensions(item, 0.025, warnings)
    result = _compute_region_value(item, {}, 0.025, warnings)

    assert dimensions == (10.0, 5.0, None)
    assert result[4:6] == (50.0, "sq. ft.")
    assert any("estimated from its image bounds" in warning for warning in warnings)


def test_linear_region_uses_pixel_length_and_rejects_missing_reference_scale():
    item = RegionMeasurementInput(
        region_id="railing-uuid",
        region_type="Glass Railing",
        measurement_method="reference_based",
        pixel_length=600,
    )
    warnings = []

    result = _compute_region_value(item, {}, 0.025, warnings)
    assert result[4:6] == (15.0, "running ft.")

    with pytest.raises(ValueError, match="reference_scale is required"):
        _compute_region_value(item, {}, None, [])


def test_linked_opening_uses_region_estimated_area_in_square_feet():
    item = RegionMeasurementInput(
        region_id="wall-uuid",
        region_type="Main Wall",
        width=10,
        height=10,
        opening_region_ids=["window-uuid"],
    )
    regions = {
        "window-uuid": SimpleNamespace(estimated_area_m2=0.9290304),
    }

    result = _compute_region_value(item, regions, None, [])
    assert result[3] == pytest.approx(10.0)
    assert result[4] == pytest.approx(90.0)

    regions["window-uuid"].estimated_area_m2 = None
    with pytest.raises(ValueError, match="has no estimated area"):
        _compute_region_value(item, regions, None, [])


def test_measurements_persist_with_uuid_project_and_region_ids():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        project = Project(name="UUID measurement test")
        db.add(project)
        db.flush()
        region = BuildingRegion(
            project_id=project.id,
            label="R1",
            region_type="Main Wall",
            polygon_coordinates=[
                {"x": 0.1, "y": 0.1},
                {"x": 0.9, "y": 0.1},
                {"x": 0.9, "y": 0.9},
                {"x": 0.1, "y": 0.9},
            ],
            mask_relative_path="masks/r1.png",
            mask_url="/masks/r1.png",
        )
        db.add(region)
        db.flush()

        payload = MeasurementBatchRequest(
            reference_scale={
                "real_world_feet": 3,
                "pixel_span": 120,
                "is_assumption": True,
            },
            items=[
                {
                    "region_id": region.id,
                    "region_type": region.region_type,
                    "measurement_method": "assumption_based",
                    "pixel_width": 400,
                    "pixel_height": 200,
                }
            ],
        )
        summary = upsert_project_measurements(db, project.id, payload)
        record = db.query(RegionMeasurement).one()

        assert summary.project_id == project.id
        assert summary.items[0].region_id == region.id
        assert record.project_id == project.id
        assert record.region_id == region.id
        assert record.area_or_length == 50

    engine.dispose()
