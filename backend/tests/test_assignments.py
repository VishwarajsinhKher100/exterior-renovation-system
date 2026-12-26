import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import app
from backend.models.material import Material
from backend.models.project import Project
from backend.models.region import Region


@pytest.fixture()
def client_and_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    db = TestingSessionLocal()

    p1 = Project(name="Villa A")
    p2 = Project(name="Villa B")
    db.add_all([p1, p2])
    db.flush()

    r1_wall = Region(project_id=p1.id, name="Main Wall", region_type="wall")
    r1_win = Region(project_id=p1.id, name="Front Window", region_type="window")
    r2_wall = Region(project_id=p2.id, name="Main Wall", region_type="wall")
    db.add_all([r1_wall, r1_win, r2_wall])

    m_paint = Material(name="White Paint", rate=40.0, coverage=100.0, labour_rate=12.0, wastage_percentage=5.0, unit="sqft")
    m_stone = Material(name="Stone Cladding", rate=180.0, coverage=25.0, labour_rate=45.0, wastage_percentage=8.0, unit="sqft")
    db.add_all([m_paint, m_stone])
    db.commit()

    client = TestClient(app)
    yield client, db, p1, p2, r1_wall, r1_win, r2_wall, m_paint, m_stone
    app.dependency_overrides.clear()


def test_assignment_replace_versions_snapshots_and_isolation(client_and_db):
    client, db, p1, p2, r1_wall, r1_win, r2_wall, m_paint, m_stone = client_and_db

    # Opening region blocked without override
    blocked = client.post(
        f"/api/projects/{p1.id}/assignments",
        json={"region_id": r1_win.id, "material_id": m_paint.id},
    )
    assert blocked.status_code == 409

    # Save Design 1 assignment
    res1 = client.post(
        f"/api/projects/{p1.id}/assignments",
        json={"region_id": r1_wall.id, "material_id": m_paint.id},
    )
    assert res1.status_code == 200
    assert res1.json()["saved_material_rate"] == 40.0

    # Replace in place
    res_replace = client.post(
        f"/api/projects/{p1.id}/assignments",
        json={"region_id": r1_wall.id, "material_id": m_stone.id},
    )
    assert res_replace.status_code == 200
    assert res_replace.json()["material_id"] == m_stone.id
    assert res_replace.json()["saved_material_rate"] == 180.0

    # Create Design 2 and assign paint independently
    v2 = client.post(f"/api/projects/{p1.id}/versions", json={"label": "Design 2"}).json()
    client.post(
        f"/api/projects/{p1.id}/assignments",
        json={"region_id": r1_wall.id, "material_id": m_paint.id, "design_version_id": v2["id"]},
    )

    # Mutate catalogue rate -> existing snapshots must NOT change silently
    m_stone.rate = 999.0
    db.commit()

    v1_id = client.get(f"/api/projects/{p1.id}/assignments").json()["versions"][0]["id"]
    bundle_v1 = client.get(f"/api/projects/{p1.id}/assignments", params={"version_id": v1_id}).json()
    bundle_v2 = client.get(f"/api/projects/{p1.id}/assignments", params={"version_id": v2["id"]}).json()

    assert bundle_v1["assignments"][0]["saved_material_rate"] == 180.0
    assert bundle_v2["assignments"][0]["material_id"] == m_paint.id

    # Project isolation on reopen
    bundle_p2 = client.get(f"/api/projects/{p2.id}/assignments").json()
    assert bundle_p2["assignments"] == []