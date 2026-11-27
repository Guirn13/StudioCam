"""Background blur and virtual image replacement powered by MediaPipe segmentation."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from core.exceptions import BackgroundImageError, ModelLoadError

BACKGROUND_MODES: tuple[str, ...] = ("none", "blur", "image")
SEGMENTATION_MAX_WIDTH = 384
TEMPORAL_MASK_ALPHA = 0.72
SOFT_RAMP_HALF_WIDTH = 0.16


@dataclass(frozen=True)
class BackgroundConfig:
    """Immutable configuration for virtual background blur or image replacement."""

    mode: str = "none"
    blur_strength: int = 25
    image_path: str = ""
    edge_softness: float = 0.5
    mask_threshold: float = 0.55

    def to_dict(self) -> dict[str, Any]:
        """Serialize background settings for preset persistence."""
        return {
            "mode": self.mode,
            "blur_strength": self.blur_strength,
            "image_path": self.image_path,
            "edge_softness": self.edge_softness,
            "mask_threshold": self.mask_threshold,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BackgroundConfig:
        """Restore a validated BackgroundConfig from a dictionary."""
        mode = str(data.get("mode", "none"))
        if mode not in BACKGROUND_MODES:
            mode = "none"

        blur_strength = int(_clamp(float(data.get("blur_strength", 25)), 5.0, 65.0))
        image_path = str(data.get("image_path", "") or "").strip()
        edge_softness = _clamp(float(data.get("edge_softness", 0.5)), 0.0, 1.0)
        mask_threshold = _clamp(float(data.get("mask_threshold", 0.55)), 0.25, 0.85)
        return cls(
            mode=mode,
            blur_strength=blur_strength,
            image_path=image_path,
            edge_softness=edge_softness,
            mask_threshold=mask_threshold,
        )


def _clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(max_value, float(value)))


def _make_odd(value: int) -> int:
    return value if value % 2 == 1 else value + 1


def _load_image_bgr_unicode(path: Path) -> np.ndarray:
    """Load an image from any Windows Unicode path using numpy + cv2.imdecode."""
    if not path.is_file():
        raise BackgroundImageError(f"Imagem de fundo não encontrada: '{path}'.")
    try:
        raw_bytes = np.fromfile(str(path), dtype=np.uint8)
        image_bgr = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
    except OSError as exc:
        raise BackgroundImageError(
            f"Não foi possível ler a imagem de fundo '{path.name}': {exc}"
        ) from exc

    if image_bgr is None or image_bgr.size == 0:
        raise BackgroundImageError(
            f"O arquivo '{path.name}' não é uma imagem válida (JPG, PNG, BMP ou WEBP)."
        )
    return image_bgr


def _resize_cover(image_bgr: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    """Resize and center-crop an image to fill (target_w, target_h) without distortion."""
    src_h, src_w = image_bgr.shape[:2]
    scale = max(target_w / src_w, target_h / src_h)
    scaled_w = max(target_w, int(round(src_w * scale)))
    scaled_h = max(target_h, int(round(src_h * scale)))

    resized = cv2.resize(image_bgr, (scaled_w, scaled_h), interpolation=cv2.INTER_AREA)
    start_x = (scaled_w - target_w) // 2
    start_y = (scaled_h - target_h) // 2
    return resized[start_y : start_y + target_h, start_x : start_x + target_w].copy()


class BackgroundProcessor:
    """Thread-safe Adapter over MediaPipe ImageSegmenter for background blur and replacement."""

    def __init__(
        self,
        model_path: Path,
        config: BackgroundConfig | None = None,
    ) -> None:
        self._model_path = model_path
        self._config: BackgroundConfig = config or BackgroundConfig()
        self._lock = threading.Lock()
        self._bypass = False

        self._segmenter: vision.ImageSegmenter | None = None
        self._last_timestamp_ms: int = 0
        self._prev_mask_small: np.ndarray | None = None

        self._source_image_path: str = ""
        self._source_image_bgr: np.ndarray | None = None
        self._fitted_cache_size: tuple[int, int] | None = None
        self._fitted_image_bgr: np.ndarray | None = None
        self._last_elapsed_ms: float = 0.0

    @property
    def config(self) -> BackgroundConfig:
        """Return the active immutable BackgroundConfig."""
        with self._lock:
            return self._config

    @property
    def last_elapsed_ms(self) -> float:
        """Return the processing time of the last frame in milliseconds."""
        with self._lock:
            return self._last_elapsed_ms

    def set_bypass(self, bypass: bool) -> None:
        """Enable or disable temporary bypass for before/after comparison."""
        with self._lock:
            self._bypass = bypass

    def set_config(self, config: BackgroundConfig) -> None:
        """Update background configuration and preload/validate background image if needed."""
        loaded_image: np.ndarray | None = None
        if config.image_path:
            loaded_image = self._load_if_changed(config.image_path)

        with self._lock:
            mode_changed = config.mode != self._config.mode
            self._config = config
            if config.image_path and loaded_image is not None:
                self._source_image_path = config.image_path
                self._source_image_bgr = loaded_image
                self._fitted_cache_size = None
                self._fitted_image_bgr = None
            elif not config.image_path:
                self._source_image_path = ""
                self._source_image_bgr = None
                self._fitted_cache_size = None
                self._fitted_image_bgr = None

            if mode_changed and config.mode == "none":
                self._prev_mask_small = None
                self._last_elapsed_ms = 0.0

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        """Apply background blur or image replacement to a BGR frame."""
        with self._lock:
            config = self._config
            bypass = self._bypass
            source_bg = self._source_image_bgr

        if bypass or config.mode == "none":
            self._set_elapsed_ms(0.0)
            return frame_bgr

        if config.mode == "image" and source_bg is None:
            self._set_elapsed_ms(0.0)
            return frame_bgr

        start = time.perf_counter()
        mask = self._compute_foreground_mask(
            frame_bgr,
            config.edge_softness,
            config.mask_threshold,
        )

        if config.mode == "blur":
            background = self._build_blurred_background(frame_bgr, config.blur_strength)
        else:
            background = self._get_fitted_background(frame_bgr.shape[1], frame_bgr.shape[0])
            if background is None:
                self._set_elapsed_ms(0.0)
                return frame_bgr

        composited = self._composite_bgr(frame_bgr, background, mask)
        self._set_elapsed_ms((time.perf_counter() - start) * 1000.0)
        return composited

    def close(self) -> None:
        """Release underlying MediaPipe resources."""
        if self._segmenter is not None:
            self._segmenter.close()
            self._segmenter = None
        self._prev_mask_small = None

    def _load_if_changed(self, image_path: str) -> np.ndarray | None:
        with self._lock:
            if image_path == self._source_image_path and self._source_image_bgr is not None:
                return None
        return _load_image_bgr_unicode(Path(image_path))

    def _ensure_segmenter(self) -> vision.ImageSegmenter:
        """Lazily initialize the MediaPipe ImageSegmenter from model bytes."""
        if self._segmenter is not None:
            return self._segmenter

        if not self._model_path.is_file():
            raise ModelLoadError(
                f"Modelo de segmentação não encontrado em '{self._model_path}'."
            )

        try:
            # Passing raw bytes avoids C++ Unicode path issues on Windows.
            model_bytes = self._model_path.read_bytes()
            options = vision.ImageSegmenterOptions(
                base_options=mp_python.BaseOptions(model_asset_buffer=model_bytes),
                running_mode=vision.RunningMode.VIDEO,
                output_category_mask=False,
                output_confidence_masks=True,
            )
            self._segmenter = vision.ImageSegmenter.create_from_options(options)
        except Exception as exc:
            raise ModelLoadError(
                f"Falha ao inicializar segmentação de fundo: {exc}"
            ) from exc
        return self._segmenter

    def _compute_foreground_mask(
        self,
        frame_bgr: np.ndarray,
        edge_softness: float,
        mask_threshold: float,
    ) -> np.ndarray:
        """Run downscaled segmentation, clean chair/face artifacts, smooth temporally, and upsample."""
        frame_h, frame_w = frame_bgr.shape[:2]
        scale = min(1.0, SEGMENTATION_MAX_WIDTH / float(frame_w))
        small_w = max(64, int(round(frame_w * scale)))
        small_h = max(64, int(round(frame_h * scale)))

        small_bgr = cv2.resize(frame_bgr, (small_w, small_h), interpolation=cv2.INTER_LINEAR)
        small_rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=small_rgb)

        timestamp_ms = self._next_timestamp_ms()
        result = self._ensure_segmenter().segment_for_video(mp_image, timestamp_ms)
        raw_mask = np.squeeze(result.confidence_masks[0].numpy_view()).astype(np.float32)

        refined = self._refine_mask(raw_mask, mask_threshold, edge_softness)

        if self._prev_mask_small is not None and self._prev_mask_small.shape == refined.shape:
            smoothed = cv2.addWeighted(
                refined,
                TEMPORAL_MASK_ALPHA,
                self._prev_mask_small,
                1.0 - TEMPORAL_MASK_ALPHA,
                0.0,
            )
        else:
            smoothed = refined.copy()
        self._prev_mask_small = smoothed

        full_mask = cv2.resize(smoothed, (frame_w, frame_h), interpolation=cv2.INTER_LINEAR)
        return np.clip(full_mask, 0.0, 1.0)

    @staticmethod
    def _refine_mask(
        raw_mask: np.ndarray,
        mask_threshold: float,
        edge_softness: float,
    ) -> np.ndarray:
        """Remap confidence to eliminate face holes and stray chair blobs while keeping soft edges."""
        low = max(0.05, mask_threshold - SOFT_RAMP_HALF_WIDTH)
        high = min(0.95, mask_threshold + SOFT_RAMP_HALF_WIDTH)
        # Soft S-ramp forces confident face pixels to 1.0 and background/chair leakage to 0.0.
        remapped = np.clip((raw_mask - low) / max(0.05, high - low), 0.0, 1.0)

        # Close internal holes (face/glasses/shirt), then open to drop small chair false positives.
        close_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        open_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        cleaned = cv2.morphologyEx(remapped, cv2.MORPH_CLOSE, close_kernel)
        cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, open_kernel)

        if edge_softness > 0.0:
            blur_size = _make_odd(3 + int(round(edge_softness * 8)))
            cleaned = cv2.GaussianBlur(cleaned, (blur_size, blur_size), 0)

        return cleaned

    def _build_blurred_background(
        self,
        frame_bgr: np.ndarray,
        blur_strength: int,
    ) -> np.ndarray:
        """Generate a creamy blurred background at half resolution for high FPS."""
        frame_h, frame_w = frame_bgr.shape[:2]
        half_w = max(2, frame_w // 2)
        half_h = max(2, frame_h // 2)

        downscaled = cv2.resize(frame_bgr, (half_w, half_h), interpolation=cv2.INTER_LINEAR)
        kernel = _make_odd(max(5, int(blur_strength)))
        blurred_half = cv2.GaussianBlur(downscaled, (kernel, kernel), 0)
        return cv2.resize(blurred_half, (frame_w, frame_h), interpolation=cv2.INTER_LINEAR)

    def _get_fitted_background(self, target_w: int, target_h: int) -> np.ndarray | None:
        """Return a cached cover-fitted background image matching the current frame size."""
        with self._lock:
            if self._source_image_bgr is None:
                return None
            if (
                self._fitted_image_bgr is not None
                and self._fitted_cache_size == (target_w, target_h)
            ):
                return self._fitted_image_bgr
            source = self._source_image_bgr

        fitted = _resize_cover(source, target_w, target_h)
        with self._lock:
            self._fitted_image_bgr = fitted
            self._fitted_cache_size = (target_w, target_h)
        return fitted

    @staticmethod
    def _composite_bgr(
        foreground_bgr: np.ndarray,
        background_bgr: np.ndarray,
        mask: np.ndarray,
    ) -> np.ndarray:
        """SIMD-accelerated alpha blend of foreground and background using the [0, 1] mask."""
        return cv2.blendLinear(foreground_bgr, background_bgr, mask, 1.0 - mask)

    def _next_timestamp_ms(self) -> int:
        now_ms = int(time.perf_counter() * 1000.0)
        if now_ms <= self._last_timestamp_ms:
            now_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = now_ms
        return now_ms

    def _set_elapsed_ms(self, elapsed_ms: float) -> None:
        with self._lock:
            self._last_elapsed_ms = elapsed_ms
