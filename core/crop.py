"""Aspect-ratio cropping, zoom/pan framing, and high-quality output resizing."""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

if TYPE_CHECKING:
    from core.face_tracker import FaceTracker

ASPECT_PRESETS: dict[str, tuple[float, float]] = {
    "16:9": (16.0, 9.0),
    "4:3": (4.0, 3.0),
    "1:1": (1.0, 1.0),
    "9:16": (9.0, 16.0),
}

OUTPUT_QUALITY_BASES: dict[str, int] = {
    "720p": 720,
    "1080p": 1080,
}


@dataclass(frozen=True)
class CropConfig:
    """Immutable framing and output resolution configuration."""

    aspect_mode: str = "16:9"
    custom_width_ratio: float = 16.0
    custom_height_ratio: float = 9.0
    zoom: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    output_quality: str = "720p"
    face_tracking_enabled: bool = False
    face_tracking_smoothing: float = 0.85

    def to_dict(self) -> dict[str, Any]:
        """Serialize crop configuration for preset storage."""
        return {
            "aspect_mode": self.aspect_mode,
            "custom_width_ratio": self.custom_width_ratio,
            "custom_height_ratio": self.custom_height_ratio,
            "zoom": self.zoom,
            "offset_x": self.offset_x,
            "offset_y": self.offset_y,
            "output_quality": self.output_quality,
            "face_tracking_enabled": self.face_tracking_enabled,
            "face_tracking_smoothing": self.face_tracking_smoothing,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CropConfig:
        """Restore a validated CropConfig from a dictionary."""
        aspect_mode = str(data.get("aspect_mode", "16:9"))
        if aspect_mode not in ASPECT_PRESETS and aspect_mode != "custom":
            aspect_mode = "16:9"

        output_quality = str(data.get("output_quality", "720p"))
        if output_quality not in OUTPUT_QUALITY_BASES:
            output_quality = "720p"

        return cls(
            aspect_mode=aspect_mode,
            custom_width_ratio=_clamp(float(data.get("custom_width_ratio", 16.0)), 1.0, 32.0),
            custom_height_ratio=_clamp(float(data.get("custom_height_ratio", 9.0)), 1.0, 32.0),
            zoom=_clamp(float(data.get("zoom", 1.0)), 1.0, 3.0),
            offset_x=_clamp(float(data.get("offset_x", 0.0)), -1.0, 1.0),
            offset_y=_clamp(float(data.get("offset_y", 0.0)), -1.0, 1.0),
            output_quality=output_quality,
            face_tracking_enabled=bool(data.get("face_tracking_enabled", False)),
            face_tracking_smoothing=_clamp(
                float(data.get("face_tracking_smoothing", 0.85)), 0.0, 0.95
            ),
        )


@dataclass(frozen=True)
class CropRect:
    """Pixel-space crop rectangle inside the source frame."""

    x: int
    y: int
    width: int
    height: int


def _clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(max_value, float(value)))


def _make_even(value: int) -> int:
    """Ensure even pixel dimensions for virtual cameras and video encoders."""
    return max(2, value - (value % 2))


def resolve_aspect_ratio(config: CropConfig) -> float:
    """Return the target width/height aspect ratio for a CropConfig."""
    if config.aspect_mode in ASPECT_PRESETS:
        w_ratio, h_ratio = ASPECT_PRESETS[config.aspect_mode]
        return w_ratio / h_ratio
    safe_w = max(1.0, config.custom_width_ratio)
    safe_h = max(1.0, config.custom_height_ratio)
    return safe_w / safe_h


def compute_output_size(config: CropConfig) -> tuple[int, int]:
    """Compute even (width, height) output dimensions for the chosen aspect and quality."""
    base = OUTPUT_QUALITY_BASES.get(config.output_quality, 720)
    ratio = resolve_aspect_ratio(config)

    if ratio >= 1.0:
        height = _make_even(base)
        width = _make_even(int(round(base * ratio)))
    else:
        width = _make_even(base)
        height = _make_even(int(round(base / ratio)))
    return width, height


def compute_crop_rect(
    frame_width: int,
    frame_height: int,
    config: CropConfig,
) -> CropRect:
    """Calculate the clamped pixel crop rectangle for the given source dimensions."""
    target_ratio = resolve_aspect_ratio(config)
    source_ratio = frame_width / frame_height

    if source_ratio > target_ratio:
        base_height = float(frame_height)
        base_width = base_height * target_ratio
    else:
        base_width = float(frame_width)
        base_height = base_width / target_ratio

    zoom = _clamp(config.zoom, 1.0, 3.0)
    crop_w = max(2, min(frame_width, int(round(base_width / zoom))))
    crop_h = max(2, min(frame_height, int(round(base_height / zoom))))

    max_x = frame_width - crop_w
    max_y = frame_height - crop_h

    norm_x = (_clamp(config.offset_x, -1.0, 1.0) + 1.0) * 0.5
    norm_y = (_clamp(config.offset_y, -1.0, 1.0) + 1.0) * 0.5

    x = int(round(max_x * norm_x))
    y = int(round(max_y * norm_y))
    return CropRect(x=x, y=y, width=crop_w, height=crop_h)


class FrameCropper:
    """Thread-safe cropper and high-quality resizer operating on BGR frames."""

    def __init__(
        self,
        config: CropConfig | None = None,
        face_tracker: FaceTracker | None = None,
    ) -> None:
        self._config: CropConfig = config or CropConfig()
        self._face_tracker = face_tracker
        self._lock = threading.Lock()

    @property
    def config(self) -> CropConfig:
        """Return the active immutable CropConfig."""
        with self._lock:
            return self._config

    def set_config(self, config: CropConfig) -> None:
        """Thread-safely replace the active CropConfig."""
        with self._lock:
            tracking_toggled_off = (
                self._config.face_tracking_enabled and not config.face_tracking_enabled
            )
            self._config = config
        if tracking_toggled_off and self._face_tracker is not None:
            self._face_tracker.reset()

    def get_output_size(self) -> tuple[int, int]:
        """Return the current output (width, height) in pixels."""
        return compute_output_size(self.config)

    def close(self) -> None:
        """Release optional face tracking resources."""
        if self._face_tracker is not None:
            self._face_tracker.close()

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        """Crop the BGR frame according to active settings and resize to output resolution."""
        config = self.config
        frame_h, frame_w = frame_bgr.shape[:2]
        rect = compute_crop_rect(frame_w, frame_h, config)

        if config.face_tracking_enabled and self._face_tracker is not None:
            offset_x, offset_y = self._face_tracker.compute_offsets(
                frame_bgr=frame_bgr,
                crop_width=rect.width,
                crop_height=rect.height,
                smoothing=config.face_tracking_smoothing,
            )
            effective_config = replace(config, offset_x=offset_x, offset_y=offset_y)
            rect = compute_crop_rect(frame_w, frame_h, effective_config)

        # Slicing creates a zero-copy NumPy view before resizing.
        cropped = frame_bgr[rect.y : rect.y + rect.height, rect.x : rect.x + rect.width]
        out_w, out_h = compute_output_size(config)

        if cropped.shape[1] == out_w and cropped.shape[0] == out_h:
            return cropped

        # INTER_LANCZOS4 preserves fine facial and text details when scaling webcam frames.
        return cv2.resize(cropped, (out_w, out_h), interpolation=cv2.INTER_LANCZOS4)
