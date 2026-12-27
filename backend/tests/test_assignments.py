import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.main import app
from app.models.material import Material
from app.models.project import Project
from app.models.region import BuildingRegion


@pytest.fixture()
def client_and_data():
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
    project = Project(name="Assignment Test Project")
    other_project = Project(name="Other Test Project")
    db.add_all([project, other_project])
    db.flush()

    wall = BuildingRegion(
        project_id=project.id,
        label="R1",
        region_type="Main Wall",
        polygon_coordinates=[
            {"x": 0.1, "y": 0.1},
            {"x": 0.9, "y": 0.1},
            {"x": 0.9, "y": 0.9},
        ],
        mask_relative_path="mask.png",
        mask_url="/mask.png",
    )
    window = BuildingRegion(
        project_id=project.id,
        label="R2",
        region_type="Window",
        is_opening=True,
        polygon_coordinates=[
            {"x": 0.2, "y": 0.2},
            {"x": 0.4, "y": 0.2},
            {"x": 0.4, "y": 0.4},
        ],
        mask_relative_path="window-mask.png",
        mask_url="/window-mask.png",
    )
    other_wall = BuildingRegion(
        project_id=other_project.id,
        label="R1",
        region_type="Main Wall",
        polygon_coordinates=[
            {"x": 0.1, "y": 0.1},
            {"x": 0.9, "y": 0.1},
            {"x": 0.9, "y": 0.9},
        ],
        mask_relative_path="other-mask.png",
        mask_url="/other-mask.png",
    )
    paint = Material(
        id="test-paint",
        name="Exterior Paint",
        category="Paint",
        description="",
        unit="Litre",
        coverage_per_unit=100.0,
        material_rate=350.0,
        labour_rate=18.0,
        wastage_percentage=8.0,
        preview_image="",
    )
    stone = Material(
        id="test-stone",
        name="Stone Cladding",
        category="Stone Cladding",
        description="",
        unit="sq. ft.",
        coverage_per_unit=1.0,
        material_rate=180.0,
        labour_rate=65.0,
        wastage_percentage=10.0,
        preview_image="",
    )
    db.add_all([wall, window, other_wall, paint, stone])
    db.commit()
    data = {
        "project": project,
        "other_project": other_project,
        "wall": wall,
        "window": window,
        "other_wall": other_wall,
        "paint": paint,
        "stone": stone,
    }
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
            yield test_client, data, testing_session
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_assign_materials_to_uuid_regions_and_keep_versions_isolated(client_and_data):
    client, data, testing_session = client_and_data
    project_id = data["project"].id
    wall_id = data["wall"].id
    paint_id = data["paint"].id
    stone_id = data["stone"].id

    initial = client.get(f"/api/projects/{project_id}/assignments")
    assert initial.status_code == 200
    initial_bundle = initial.json()
    assert initial_bundle["project_id"] == project_id
    assert len(initial_bundle["versions"]) == 1
    version_id = initial_bundle["active_version_id"]

    assigned = client.post(
        f"/api/projects/{project_id}/assignments",
        json={"region_id": wall_id, "material_id": paint_id},
    )
    assert assigned.status_code == 200
    assert assigned.json()["region_id"] == wall_id
    assert assigned.json()["material_id"] == paint_id
    assert assigned.json()["region_name"] == "R1"
    assert assigned.json()["saved_material_rate"] == 350.0

    replacement = client.post(
        f"/api/projects/{project_id}/assignments",
        json={"region_id": wall_id, "material_id": stone_id},
    )
    assert replacement.status_code == 200
    assert replacement.json()["assignment_id"] == assigned.json()["assignment_id"]
    assert replacement.json()["saved_material_rate"] == 180.0

    blocked_opening = client.post(
        f"/api/projects/{project_id}/assignments",
        json={"region_id": data["window"].id, "material_id": paint_id},
    )
    assert blocked_opening.status_code == 409

    overridden = client.post(
        f"/api/projects/{project_id}/assignments",
        json={
            "region_id": data["window"].id,
            "material_id": paint_id,
            "allow_opening_override": True,
        },
    )
    assert overridden.status_code == 200
    assert overridden.json()["override_opening_warning"] is True

    created_version = client.post(
        f"/api/projects/{project_id}/versions",
        json={"label": "Alternative"},
    )
    assert created_version.status_code == 201
    alternative_id = created_version.json()["id"]

    alternative_assignment = client.post(
        f"/api/projects/{project_id}/assignments",
        json={
            "region_id": wall_id,
            "material_id": paint_id,
            "design_version_id": alternative_id,
        },
    )
    assert alternative_assignment.status_code == 200

    original_bundle = client.get(
        f"/api/projects/{project_id}/assignments",
        params={"version_id": version_id},
    )
    assert original_bundle.status_code == 200
    assert len(original_bundle.json()["assignments"]) == 2
    assert original_bundle.json()["assignments"][0]["material_id"] in {
        paint_id,
        stone_id,
    }

    other_bundle = client.get(
        f"/api/projects/{data['other_project'].id}/assignments"
    )
    assert other_bundle.status_code == 200
    assert other_bundle.json()["assignments"] == []

    with testing_session() as db:
        stored = db.query(Material).filter(Material.id == stone_id).one()
        stored.material_rate = 220.0
        db.commit()

    refreshed = client.post(
        f"/api/projects/{project_id}/assignments/refresh-rates",
        json={"design_version_id": version_id},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["refreshed_count"] == 2
