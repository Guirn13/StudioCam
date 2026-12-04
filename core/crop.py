from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

from core.math_utils import clamp, make_even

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

TRACKING_MIN_WIDESCREEN_ZOOM = 1.3
TRACKING_DEFAULT_WIDESCREEN_ZOOM = 1.4
MIN_CUSTOM_SIZE = 160
MAX_CUSTOM_WIDTH = 3840
MAX_CUSTOM_HEIGHT = 2160
DEFAULT_CUSTOM_WIDTH = 1280
DEFAULT_CUSTOM_HEIGHT = 720


@dataclass(frozen=True)
class CropConfig:
    aspect_mode: str = "16:9"
    custom_width: int = DEFAULT_CUSTOM_WIDTH
    custom_height: int = DEFAULT_CUSTOM_HEIGHT
    zoom: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    output_quality: str = "720p"
    face_tracking_enabled: bool = False
    face_tracking_smoothing: float = 0.85

    def to_dict(self) -> dict[str, Any]:
        return {
            "aspect_mode": self.aspect_mode,
            "custom_width": self.custom_width,
            "custom_height": self.custom_height,
            "zoom": self.zoom,
            "offset_x": self.offset_x,
            "offset_y": self.offset_y,
            "output_quality": self.output_quality,
            "face_tracking_enabled": self.face_tracking_enabled,
            "face_tracking_smoothing": self.face_tracking_smoothing,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CropConfig:
        aspect_mode = str(data.get("aspect_mode", "16:9"))
        if aspect_mode not in ASPECT_PRESETS and aspect_mode != "custom":
            aspect_mode = "16:9"

        output_quality = str(data.get("output_quality", "720p"))
        if output_quality not in OUTPUT_QUALITY_BASES:
            output_quality = "720p"

        custom_width = make_even(
            int(clamp(float(data.get("custom_width", DEFAULT_CUSTOM_WIDTH)), MIN_CUSTOM_SIZE, MAX_CUSTOM_WIDTH))
        )
        custom_height = make_even(
            int(clamp(float(data.get("custom_height", DEFAULT_CUSTOM_HEIGHT)), MIN_CUSTOM_SIZE, MAX_CUSTOM_HEIGHT))
        )

        return cls(
            aspect_mode=aspect_mode,
            custom_width=custom_width,
            custom_height=custom_height,
            zoom=clamp(float(data.get("zoom", 1.0)), 1.0, 3.0),
            offset_x=clamp(float(data.get("offset_x", 0.0)), -1.0, 1.0),
            offset_y=clamp(float(data.get("offset_y", 0.0)), -1.0, 1.0),
            output_quality=output_quality,
            face_tracking_enabled=bool(data.get("face_tracking_enabled", False)),
            face_tracking_smoothing=clamp(
                float(data.get("face_tracking_smoothing", 0.85)), 0.0, 0.95
            ),
        )


@dataclass(frozen=True)
class CropRect:
    x: int
    y: int
    width: int
    height: int


def resolve_aspect_ratio(config: CropConfig) -> float:
    if config.aspect_mode in ASPECT_PRESETS:
        w_ratio, h_ratio = ASPECT_PRESETS[config.aspect_mode]
        return w_ratio / h_ratio
    safe_w = max(float(MIN_CUSTOM_SIZE), float(config.custom_width))
    safe_h = max(float(MIN_CUSTOM_SIZE), float(config.custom_height))
    return safe_w / safe_h


def compute_output_size(config: CropConfig) -> tuple[int, int]:
    if config.aspect_mode == "custom":
        width = make_even(int(clamp(config.custom_width, MIN_CUSTOM_SIZE, MAX_CUSTOM_WIDTH)))
        height = make_even(int(clamp(config.custom_height, MIN_CUSTOM_SIZE, MAX_CUSTOM_HEIGHT)))
        return width, height

    base = OUTPUT_QUALITY_BASES.get(config.output_quality, 720)
    ratio = resolve_aspect_ratio(config)

    if ratio >= 1.0:
        height = make_even(base)
        width = make_even(int(round(base * ratio)))
    else:
        width = make_even(base)
        height = make_even(int(round(base / ratio)))
    return width, height


def ensure_tracking_headroom(config: CropConfig) -> CropConfig:
    if (
        config.face_tracking_enabled
        and config.aspect_mode == "16:9"
        and config.zoom < TRACKING_MIN_WIDESCREEN_ZOOM
    ):
        return replace(config, zoom=TRACKING_DEFAULT_WIDESCREEN_ZOOM)
    return config


def compute_crop_rect(
    frame_width: int,
    frame_height: int,
    config: CropConfig,
) -> CropRect:
    target_ratio = resolve_aspect_ratio(config)
    source_ratio = frame_width / frame_height

    if source_ratio > target_ratio:
        base_height = float(frame_height)
        base_width = base_height * target_ratio
    else:
        base_width = float(frame_width)
        base_height = base_width / target_ratio

    zoom = clamp(config.zoom, 1.0, 3.0)
    crop_w = max(2, min(frame_width, int(round(base_width / zoom))))
    crop_h = max(2, min(frame_height, int(round(base_height / zoom))))

    max_x = frame_width - crop_w
    max_y = frame_height - crop_h

    norm_x = (clamp(config.offset_x, -1.0, 1.0) + 1.0) * 0.5
    norm_y = (clamp(config.offset_y, -1.0, 1.0) + 1.0) * 0.5

    x = int(round(max_x * norm_x))
    y = int(round(max_y * norm_y))
    return CropRect(x=x, y=y, width=crop_w, height=crop_h)


class FrameCropper:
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
        with self._lock:
            return self._config

    def set_config(self, config: CropConfig) -> None:
        with self._lock:
            tracking_toggled_off = (
                self._config.face_tracking_enabled and not config.face_tracking_enabled
            )
            self._config = config
        if tracking_toggled_off and self._face_tracker is not None:
            self._face_tracker.reset()

    def get_output_size(self) -> tuple[int, int]:
        return compute_output_size(self.config)

    def close(self) -> None:
        if self._face_tracker is not None:
            self._face_tracker.close()

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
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

        cropped = frame_bgr[rect.y : rect.y + rect.height, rect.x : rect.x + rect.width]
        out_w, out_h = compute_output_size(config)

        if cropped.shape[1] == out_w and cropped.shape[0] == out_h:
            return cropped

        return cv2.resize(cropped, (out_w, out_h), interpolation=cv2.INTER_LANCZOS4)
