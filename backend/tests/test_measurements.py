import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.main import app
from app.models.project import Project
from app.models.region import BuildingRegion


@pytest.fixture()
def client_and_regions():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=engine)

    db = testing_session()
    project = Project(name="Measurement Test Project")
    db.add(project)
    db.flush()

    def add_region(label, region_type):
        region = BuildingRegion(
            project_id=project.id,
            label=label,
            region_type=region_type,
            polygon_coordinates=[
                {"x": 0.1, "y": 0.1},
                {"x": 0.9, "y": 0.1},
                {"x": 0.9, "y": 0.9},
                {"x": 0.1, "y": 0.9},
            ],
            mask_relative_path=f"masks/{label}.png",
            mask_url=f"/masks/{label}.png",
        )
        db.add(region)
        db.flush()
        return region.id

    ids = {
        "wall": add_region("R1", "Main Wall"),
        "pillar": add_region("R2", "Pillar"),
        "railing": add_region("R3", "Glass Railing"),
    }
    project_id = project.id
    db.commit()
    db.close()

    def override_get_db():
        session = testing_session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client, project_id, ids
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_wall_net_area_pillar_railing_and_persistence(client_and_regions):
    client, project_id, ids = client_and_regions

    payload = {
        "reference_scale": {
            "reference_label": "Door width",
            "real_world_feet": 3.0,
            "pixel_span": 120.0,
            "is_assumption": False,
        },
        "items": [
            {
                "region_id": ids["wall"],
                "region_type": "Main Wall",
                "measurement_method": "user_measured",
                "width": 20.0,
                "height": 10.0,
                "openings_deducted": 41.0,  # 20 + 21 -> 159 sq. ft.
                "confirmed": True,
            },
            {
                "region_id": ids["pillar"],
                "region_type": "Pillar",
                "measurement_method": "user_measured",
                "width": 2.0,
                "depth": 2.0,
                "height": 10.0,
                "exposed_sides": 4,
            },
            {
                "region_id": ids["railing"],
                "region_type": "Glass Railing",
                "measurement_method": "reference_based",
                "pixel_length": 600.0,  # 600 * 0.025 = 15 running ft.
            },
        ],
    }

    res = client.post(f"/api/projects/{project_id}/measurements", json=payload)
    assert res.status_code == 200
    data = res.json()

    assert data["feet_per_pixel"] == 0.025
    by_region = {item["region_id"]: item for item in data["items"]}
    assert by_region[ids["wall"]]["area_or_length"] == 159.0
    assert by_region[ids["pillar"]]["area_or_length"] == 80.0
    assert by_region[ids["railing"]]["area_or_length"] == 15.0
    assert data["railing_running_ft"] == 15.0

    # Reopen / fetch separately to verify persistence
    reopened = client.get(f"/api/projects/{project_id}/measurements")
    assert reopened.status_code == 200
    assert reopened.json()["wall_net_area_sq_ft"] == 159.0


def test_rejects_negative_dimensions_and_invalid_scale(client_and_regions):
    client, project_id, ids = client_and_regions

    bad_payload = {
        "reference_scale": {"real_world_feet": 3.0, "pixel_span": 0.0},
        "items": [
            {
                "region_id": ids["wall"],
                "region_type": "Main Wall",
                "width": -10.0,
                "height": 10.0,
            }
        ],
    }
    res = client.post(f"/api/projects/{project_id}/measurements", json=bad_payload)
    assert res.status_code == 422


def test_assumption_based_area_uses_region_polygon_and_reference_scale(client_and_regions):
    client, project_id, ids = client_and_regions
    payload = {
        "reference_scale": {
            "reference_label": "Door width",
            "real_world_feet": 3.0,
            "pixel_span": 120.0,
            "is_assumption": True,
        },
        "items": [
            {
                "region_id": ids["wall"],
                "region_type": "Main Wall",
                "measurement_method": "assumption_based",
                "pixel_width": 800.0,
                "pixel_height": 800.0,
            }
        ],
    }

    response = client.post(
        f"/api/projects/{project_id}/measurements",
        json=payload,
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["width"] == 20.0
    assert item["height"] == 20.0
    assert item["area_or_length"] == 400.0
