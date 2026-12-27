from io import BytesIO
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.session import Base, get_db
from app.main import app


def _make_image_bytes(width: int, height: int, fmt: str = "JPEG", color=(120, 130, 140)) -> bytes:
    if fmt == "PNG" and width == 640:
        arr = np.zeros((height, width, 3), dtype=np.uint8)
        arr[:] = np.array(color, dtype=np.uint8)
        arr[:, ::4, 0] = 150
        arr[::4, :, 1] = 170
        arr[::8, ::8, 2] = 190
    else:
        rng = np.random.default_rng(42)
        arr = rng.integers(
            low=max(0, min(color) - 35),
            high=min(255, max(color) + 35),
            size=(height, width, 3),
            dtype=np.uint8,
        )
    img = Image.fromarray(arr, mode="RGB")
    buf = BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def test_upload_flow_and_edge_cases(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir()

    monkeypatch.setattr(settings, "uploads_dir", uploads_dir)
    monkeypatch.setattr(settings, "max_upload_bytes", 250_000)

    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    try:
        # 1. Valid JPG
        jpg_bytes = _make_image_bytes(800, 600, "JPEG")
        res = client.post(
            "/api/projects/upload",
            data={"project_name": "Oak House"},
            files={"file": ("house.jpg", jpg_bytes, "image/jpeg")},
        )
        assert res.status_code == 201
        body = res.json()
        project_id = body["project_id"]
        assert body["image_metadata"]["dimensions"] == {"width": 800, "height": 600}
        assert body["image_metadata"]["preview_url"].startswith(f"/uploads/{project_id}/")
        assert (uploads_dir / project_id / body["image_metadata"]["stored_filename"]).exists()

        # 2. Valid PNG attached to existing project_id
        png_bytes = _make_image_bytes(640, 480, "PNG")
        res_png = client.post(
            "/api/projects/upload",
            data={"project_id": project_id},
            files={"file": ("facade.png", png_bytes, "image/png")},
        )
        assert res_png.status_code == 201
        assert res_png.json()["project_id"] == project_id

        # 3. Unsupported format
        res_bad_ext = client.post(
            "/api/projects/upload",
            files={"file": ("house.webp", jpg_bytes, "image/webp")},
        )
        assert res_bad_ext.status_code == 415

        # 4. Corrupted image
        res_corrupt = client.post(
            "/api/projects/upload",
            files={"file": ("broken.jpg", b"not-a-real-image", "image/jpeg")},
        )
        assert res_corrupt.status_code == 400

        # 5. Tiny image
        tiny_bytes = _make_image_bytes(100, 80, "JPEG")
        res_tiny = client.post(
            "/api/projects/upload",
            files={"file": ("tiny.jpg", tiny_bytes, "image/jpeg")},
        )
        assert res_tiny.status_code == 400

        # 6. Oversized file
        oversized_bytes = _make_image_bytes(2400, 1800, "PNG")
        res_big = client.post(
            "/api/projects/upload",
            files={"file": ("huge.png", oversized_bytes, "image/png")},
        )
        assert res_big.status_code == 413

        # 7. Missing file
        res_missing = client.post("/api/projects/upload", data={"project_name": "No File"})
        assert res_missing.status_code in (400, 422)
    finally:
        app.dependency_overrides.clear()
