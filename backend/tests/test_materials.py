import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.main import app
from app.services.material_seed import seed_materials


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    with TestingSessionLocal() as db:
        first_count = seed_materials(db)
        second_count = seed_materials(db)
        assert first_count == 7
        assert second_count == 0

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_list_and_filter_materials(client: TestClient):
    all_resp = client.get("/api/materials")
    assert all_resp.status_code == 200
    assert len(all_resp.json()) == 7

    paint_resp = client.get("/api/materials", params={"category": "Paint"})
    assert paint_resp.status_code == 200
    paint_items = paint_resp.json()
    assert len(paint_items) == 1
    assert paint_items[0]["material_rate"] == 350.0
    assert paint_items[0]["coverage_per_unit"] == 100.0

    search_resp = client.get("/api/materials", params={"search": "Railing"})
    assert search_resp.status_code == 200
    assert len(search_resp.json()) == 2


def test_get_material_and_404(client: TestClient):
    ok = client.get("/api/materials/mat-stone-cladding-01")
    assert ok.status_code == 200
    assert ok.json()["material_rate"] == 180.0

    missing = client.get("/api/materials/does-not-exist")
    assert missing.status_code == 404


def test_create_and_update_validation(client: TestClient):
    bad_create = client.post(
        "/api/materials",
        json={
            "name": "Bad Tile",
            "category": "Tiles",
            "unit": "sq. ft.",
            "coverage_per_unit": -1.0,
            "material_rate": -50.0,
            "wastage_percentage": 150.0,
        },
    )
    assert bad_create.status_code == 422

    created = client.post(
        "/api/materials",
        json={
            "name": "Custom Brick",
            "category": "Tiles",
            "description": "Demo brick",
            "unit": "sq. ft.",
            "coverage_per_unit": 1.0,
            "material_rate": 140.0,
            "labour_rate": 40.0,
            "wastage_percentage": 6.0,
        },
    )
    assert created.status_code == 201
    mid = created.json()["material_id"]

    bad_update = client.put(
        f"/api/materials/{mid}",
        json={"wastage_percentage": -5.0},
    )
    assert bad_update.status_code == 422

    updated = client.put(
        f"/api/materials/{mid}",
        json={"material_rate": 155.0},
    )
    assert updated.status_code == 200
    assert updated.json()["material_rate"] == 155.0