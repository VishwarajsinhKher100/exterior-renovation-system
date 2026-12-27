from abc import ABC, abstractmethod
from dataclasses import dataclass
import os
from pathlib import Path
import httpx


class AIProviderError(RuntimeError):
    """Raised when an AI inpainting provider fails, times out, or is unconfigured."""


@dataclass
class InpaintingResult:
    output_path: Path
    prompt_used: str
    provider: str


def build_geometry_preserving_prompt(
    region_assignments: list[dict],
    prompt_override: str | None = None,
) -> str:
    parts = [
        "Photorealistic exterior house renovation preview.",
        "Strictly preserve building geometry, roofline, floors, windows, doors, balconies, shadows, and camera angle.",
    ]
    for item in region_assignments:
        r_type = (item.get("region_type") or "region").lower()
        name = item.get("region_name") or r_type
        mat = item.get("material")
        if mat and r_type not in {"window", "door", "opening", "glazing"}:
            parts.append(f"Apply {getattr(mat, 'name', 'finish')} to {name} ({r_type}).")
    if prompt_override:
        parts.append(prompt_override.strip())
    return " ".join(parts)


class BaseInpaintingAdapter(ABC):
    @abstractmethod
    def generate(
        self,
        original_image_path: Path,
        combined_mask_path: Path | None,
        output_image_path: Path,
        prompt: str,
        strength: float = 0.55,
    ) -> InpaintingResult:
        raise NotImplementedError


class HttpInpaintingAdapter(BaseInpaintingAdapter):
    """Reads API key/endpoint from server env vars; never exposes secrets to frontend."""

    def __init__(
        self,
        endpoint_url: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float = 20.0,
    ):
        self.endpoint_url = endpoint_url or os.getenv("AI_INPAINTING_ENDPOINT_URL", "").strip()
        self.api_key = api_key or os.getenv("AI_INPAINTING_API_KEY", "").strip()
        self.timeout_seconds = timeout_seconds

    def generate(
        self,
        original_image_path: Path,
        combined_mask_path: Path | None,
        output_image_path: Path,
        prompt: str,
        strength: float = 0.55,
    ) -> InpaintingResult:
        if not self.endpoint_url or not self.api_key:
            raise AIProviderError("AI inpainting provider is not configured on the server.")

        try:
            with open(original_image_path, "rb") as img_f:
                files = {"image": (original_image_path.name, img_f, "image/png")}
                mask_handle = None
                if combined_mask_path and combined_mask_path.exists():
                    mask_handle = open(combined_mask_path, "rb")
                    files["mask"] = (combined_mask_path.name, mask_handle, "image/png")
                try:
                    resp = httpx.post(
                        self.endpoint_url,
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        data={"prompt": prompt, "strength": str(strength)},
                        files=files,
                        timeout=self.timeout_seconds,
                    )
                finally:
                    if mask_handle:
                        mask_handle.close()
        except httpx.TimeoutException as exc:
            raise AIProviderError("AI inpainting provider timed out.") from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"AI inpainting request failed: {exc}") from exc

        if resp.status_code >= 400:
            raise AIProviderError(f"AI inpainting provider returned HTTP {resp.status_code}.")

        output_image_path.parent.mkdir(parents=True, exist_ok=True)
        output_image_path.write_bytes(resp.content)
        return InpaintingResult(
            output_path=output_image_path,
            prompt_used=prompt,
            provider="http_inpainting",
        )
