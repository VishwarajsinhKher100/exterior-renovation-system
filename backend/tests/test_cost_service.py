import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.session import Base
from app.schemas.estimation import (
    EstimationCalculateRequest,
    EstimationLineInput,
    EstimationLineOverride,
    LabourMethod,
)
from app.services.cost_service import calculate_renovation_estimate, get_saved_estimate


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_assignment_case_5000():
    req = EstimationCalculateRequest(
        lines=[
            EstimationLineInput(
                building_section="Wall",
                material_name="Paint",
                material_type="paint",
                area_or_length=100,
                coverage=10,
                wastage_percentage=0,
                coats=1,
                material_rate=200,
                labour_rate=30,
                labour_method=LabourMethod.AREA,
            )
        ]
    )
    res = calculate_renovation_estimate(req)
    assert res.lines[0].required_quantity == pytest.approx(10.0)
    assert res.lines[0].material_cost == pytest.approx(2000.0)
    assert res.lines[0].labour_cost == pytest.approx(3000.0)
    assert res.grand_total == pytest.approx(5000.0)


def test_illustrative_83050_check():
    # Paint: 500 sq ft, 2 coats, 100 cov, 10% wastage -> 11 L * 350 = 3850; area labour 500 * 20 = 10000 => 13850
    # Cladding: 400 sq ft, 1 cov, 10% wastage -> 440 * 120 = 52800; area labour 400 * 41 = 16400 => 69200
    # Total = 13850 + 69200 = 83050
    req = EstimationCalculateRequest(
        lines=[
            EstimationLineInput(
                building_section="Facade Paint",
                material_name="Exterior Paint",
                material_type="paint",
                area_or_length=500,
                coverage=100,
                wastage_percentage=10,
                coats=2,
                material_rate=350,
                labour_rate=20,
                labour_method=LabourMethod.AREA,
            ),
            EstimationLineInput(
                building_section="Feature Wall",
                material_name="Stone Cladding",
                material_type="stone_cladding",
                area_or_length=400,
                coverage=1,
                wastage_percentage=10,
                material_rate=120,
                labour_rate=41,
                labour_method=LabourMethod.AREA,
            ),
        ]
    )
    res = calculate_renovation_estimate(req)
    assert res.grand_total == pytest.approx(83050.0)


def test_override_recalculation_and_project_isolation(db_session):
    base_line = EstimationLineInput(
        region_id="r1",
        building_section="Balcony Railing",
        material_name="Steel Railing",
        material_type="railings",
        area_or_length=20,
        is_linear=True,
        coverage=1,
        wastage_percentage=0,
        material_rate=500,
        labour_rate=100,
        labour_method=LabourMethod.QUANTITY,
    )
    req_a = EstimationCalculateRequest(
        project_id="proj-a",
        design_version=1,
        save=True,
        lines=[base_line],
        overrides=[EstimationLineOverride(region_id="r1", material_rate=600)],
    )
    res_a = calculate_renovation_estimate(req_a, db=db_session)
    assert res_a.saved is True
    assert res_a.grand_total == pytest.approx(14000.0)

    assert get_saved_estimate(db_session, "proj-b", 1) is None
    restored_a = get_saved_estimate(db_session, "proj-a", 1)
    assert restored_a is not None
    assert restored_a.grand_total == pytest.approx(14000.0)


def test_invalid_rates_rejected():
    with pytest.raises(ValidationError):
        EstimationLineInput(
            building_section="Wall",
            material_name="Paint",
            material_type="paint",
            area_or_length=100,
            coverage=0,
            material_rate=-10,
            labour_rate=20,
        )
