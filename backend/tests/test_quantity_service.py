import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.routes.quantities import router as quantities_router
from app.schemas.quantity import QuantityCalculationRequest, TileDimensions
from app.services.quantity_service import calculate_material_quantity


def test_quantity_endpoint_is_available_under_api_prefix():
    app = FastAPI()
    app.include_router(quantities_router)

    response = TestClient(app).post(
        "/api/quantities/calculate",
        json={
            "material_type": "paint",
            "area_or_length": 200,
            "coverage": 100,
            "wastage_percentage": 10,
            "coats": 2,
        },
    )

    assert response.status_code == 200
    assert response.json()["final_required_quantity"] == pytest.approx(4.4)


def test_paint_200_sqft_two_coats_ten_pct_wastage():
    req = QuantityCalculationRequest(
        material_type="paint",
        area_or_length=200,
        coverage=100,
        wastage_percentage=10,
        coats=2,
    )
    res = calculate_material_quantity(req)
    assert res.unit == "litres"
    assert res.base_quantity == pytest.approx(4.0)
    assert res.wastage_quantity == pytest.approx(0.4)
    assert res.final_required_quantity == pytest.approx(4.4)


def test_paint_500_sqft_example():
    req = QuantityCalculationRequest(
        material_type="paint",
        area_or_length=500,
        coverage=100,
        wastage_percentage=10,
        coats=2,
    )
    res = calculate_material_quantity(req)
    assert res.base_quantity == pytest.approx(10.0)
    assert res.wastage_quantity == pytest.approx(1.0)
    assert res.final_required_quantity == pytest.approx(11.0)


def test_tiles_100_sqft_2x2_ceil():
    req = QuantityCalculationRequest(
        material_type="tiles",
        area_or_length=100,
        wastage_percentage=10,
        tile_dimensions=TileDimensions(width_ft=2, height_ft=2),
    )
    res = calculate_material_quantity(req)
    assert res.unit == "tiles"
    assert res.base_quantity == pytest.approx(25.0)
    assert res.wastage_quantity == pytest.approx(2.5)
    assert res.final_required_quantity == 28.0


def test_stone_cladding_150_sqft_default_coverage():
    req = QuantityCalculationRequest(
        material_type="stone_cladding",
        area_or_length=150,
        wastage_percentage=10,
    )
    res = calculate_material_quantity(req)
    assert res.unit == "sq. ft."
    assert res.base_quantity == pytest.approx(150.0)
    assert res.wastage_quantity == pytest.approx(15.0)
    assert res.final_required_quantity == pytest.approx(165.0)


def test_railings_with_allowance_and_wastage():
    req = QuantityCalculationRequest(
        material_type="railings",
        area_or_length=40,
        allowance_length=4,
        wastage_percentage=5,
    )
    res = calculate_material_quantity(req)
    assert res.unit == "running ft."
    assert res.base_quantity == pytest.approx(44.0)
    assert res.wastage_quantity == pytest.approx(2.2)
    assert res.final_required_quantity == pytest.approx(46.2)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"material_type": "paint", "area_or_length": 0, "coverage": 100},
        {"material_type": "paint", "area_or_length": -50, "coverage": 100},
        {"material_type": "paint", "area_or_length": 100, "coverage": 0},
        {"material_type": "paint", "area_or_length": 100, "coverage": 100, "wastage_percentage": -1},
        {"material_type": "tiles", "area_or_length": 100},  # missing tile_dimensions
        {"material_type": "tiles", "area_or_length": 100, "tile_dimensions": {"width_ft": 0, "height_ft": 2}},
    ],
)
def test_invalid_inputs_rejected(kwargs):
    with pytest.raises(ValidationError):
        QuantityCalculationRequest(**kwargs)
