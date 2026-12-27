from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Exterior Renovation API"
    database_url: str = f"sqlite:///{BACKEND_ROOT / 'renovation.db'}"
    uploads_dir: Path = BACKEND_ROOT / "uploads"
    generated_dir: Path = BACKEND_ROOT / "generated"
    reports_dir: Path = BACKEND_ROOT / "reports"

    # File & dimension constraints
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB
    min_width: int = 300
    min_height: int = 200
    max_width: int = 12000
    max_height: int = 12000

    # Optional separate processing copy (never mutates original)
    processing_max_dimension: int = 2048
    save_processing_copy: bool = False

    # Configurable MVP quality heuristic thresholds
    dark_luma_threshold: float = 45.0
    bright_luma_threshold: float = 220.0
    dark_clip_ratio_threshold: float = 0.35
    bright_clip_ratio_threshold: float = 0.25
    blur_laplacian_threshold: float = 80.0
    structure_edge_density_min: float = 0.015
    structure_edge_density_max: float = 0.45

    # AI segmentation assist (pretrained SAM/SAM 2 or external adapter)
    ai_assist_enabled: bool = True
    ai_adapter_backend: str = "heuristic_fallback"  # "sam2" | "http" | "heuristic_fallback"
    ai_checkpoint_path: Path | None = None
    ai_model_cfg: str = "sam2_hiera_l.yaml"
    ai_device: str = "cpu"
    ai_external_url: str | None = None
    ai_assist_timeout_sec: float = 15.0
    ai_max_candidates: int = 3
    ai_min_contour_area_ratio: float = 0.002


settings = Settings()