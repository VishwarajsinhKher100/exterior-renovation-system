from io import BytesIO
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.session import Base, get_db
from app.main import app


def _jpg_bytes(w: int = 800, h: int = 600) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (w, h), (135, 145, 155)).save(buf, format="JPEG")
    return buf.getvalue()


def test_regions_crud_validation_and_project_isolation(tmp_path, monkeypatch):
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir()
    monkeypatch.setattr(settings, "uploads_dir", uploads_dir)

    engine = create_engine(
        f"sqlite:///{tmp_path / 'regions_test.db'}",
        connect_args={"check_same_thread": False},
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    try:
        # Create two separate projects via upload
        p1 = client.post(
            "/api/projects/upload",
            data={"project_name": "House A"},
            files={"file": ("a.jpg", _jpg_bytes(), "image/jpeg")},
        ).json()["project_id"]
        p2 = client.post(
            "/api/projects/upload",
            data={"project_name": "House B"},
            files={"file": ("b.jpg", _jpg_bytes(), "image/jpeg")},
        ).json()["project_id"]

        # Create Main Wall, Balcony, Pillar, Window
        wall = client.post(
            f"/api/projects/{p1}/regions",
            json={
                "label": "R1",
                "region_type": "Main Wall",
                "polygon_coordinates": [
                    {"x": 0.1, "y": 0.2},
                    {"x": 0.8, "y": 0.2},
                    {"x": 0.8, "y": 0.7},
                    {"x": 0.1, "y": 0.7},
                ],
            },
        )
        assert wall.status_code == 201
        wall_data = wall.json()
        assert wall_data["is_opening"] is False
        assert (uploads_dir / p1 / "masks" / f"mask_{wall_data['region_id']}.png").exists()

        win = client.post(
            f"/api/projects/{p1}/regions",
            json={
                "label": "R2",
                "region_type": "Window",
                "polygon_coordinates": [
                    {"x": 0.2, "y": 0.3},
                    {"x": 0.35, "y": 0.3},
                    {"x": 0.35, "y": 0.5},
                    {"x": 0.2, "y": 0.5},
                ],
            },
        )
        assert win.status_code == 201
        assert win.json()["is_opening"] is True

        # Reject degenerate/zero-area polygon
        bad = client.post(
            f"/api/projects/{p1}/regions",
            json={
                "region_type": "Pillar",
                "polygon_coordinates": [
                    {"x": 0.2, "y": 0.2},
                    {"x": 0.2, "y": 0.2},
                    {"x": 0.2, "y": 0.2},
                ],
            },
        )
        assert bad.status_code == 422

        # Move vertex, change type, and confirm
        updated = client.put(
            f"/api/projects/{p1}/regions/{wall_data['region_id']}",
            json={
                "region_type": "Balcony",
                "confirmed": True,
                "polygon_coordinates": [
                    {"x": 0.15, "y": 0.25},
                    {"x": 0.85, "y": 0.25},
                    {"x": 0.85, "y": 0.75},
                    {"x": 0.15, "y": 0.75},
                ],
            },
        )
        assert updated.status_code == 200
        assert updated.json()["region_type"] == "Balcony"
        assert updated.json()["confirmed"] is True

        # Reload across reopen & verify P2 is isolated
        p1_list = client.get(f"/api/projects/{p1}/regions").json()
        p2_list = client.get(f"/api/projects/{p2}/regions").json()
        assert len(p1_list["regions"]) == 2
        assert p1_list["all_confirmed"] is False
        assert len(p2_list["regions"]) == 0

        # Delete window
        deleted = client.delete(f"/api/projects/{p1}/regions/{win.json()['region_id']}")
        assert deleted.status_code == 204
        assert len(client.get(f"/api/projects/{p1}/regions").json()["regions"]) == 1
    finally:
        app.dependency_overrides.clear()