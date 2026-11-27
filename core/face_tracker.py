"""Smooth automatic face tracking for auto-framing using MediaPipe FaceDetector."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from core.exceptions import ModelLoadError

DETECTION_MAX_WIDTH = 320
DEADZONE_THRESHOLD = 0.025
# Place the face slightly above vertical center (rule-of-thirds headroom).
HEADROOM_Y_OFFSET = 0.06


@dataclass(frozen=True)
class FaceTarget:
    """Normalized face center coordinates in [0.0, 1.0] frame space."""

    center_x: float
    center_y: float


def _clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(max_value, float(value)))


class FaceTracker:
    """Adapter over MediaPipe FaceDetector producing smoothed normalized pan offsets."""

    def __init__(self, model_path: Path, min_confidence: float = 0.5) -> None:
        self._model_path = model_path
        self._min_confidence = min_confidence
        self._detector: vision.FaceDetector | None = None
        self._last_timestamp_ms: int = 0
        self._smooth_x: float = 0.5
        self._smooth_y: float = 0.5
        self._has_state: bool = False

    def reset(self) -> None:
        """Reset smoothing state back to frame center."""
        self._smooth_x = 0.5
        self._smooth_y = 0.5
        self._has_state = False

    def compute_offsets(
        self,
        frame_bgr: np.ndarray,
        crop_width: int,
        crop_height: int,
        smoothing: float,
    ) -> tuple[float, float]:
        """Detect the primary face and return smoothed CropConfig (offset_x, offset_y) in [-1, 1]."""
        frame_h, frame_w = frame_bgr.shape[:2]
        target = self._detect_primary_face(frame_bgr)

        if target is not None:
            desired_x = target.center_x
            desired_y = _clamp(target.center_y + HEADROOM_Y_OFFSET, 0.0, 1.0)
            self._update_smoothed_center(desired_x, desired_y, smoothing)

        return self._center_to_crop_offsets(
            self._smooth_x,
            self._smooth_y,
            frame_w,
            frame_h,
            crop_width,
            crop_height,
        )

    def close(self) -> None:
        """Release underlying MediaPipe resources."""
        if self._detector is not None:
            self._detector.close()
            self._detector = None

    def _ensure_detector(self) -> vision.FaceDetector:
        """Lazily initialize MediaPipe FaceDetector from model bytes."""
        if self._detector is not None:
            return self._detector

        if not self._model_path.is_file():
            raise ModelLoadError(
                f"Modelo de detecção facial não encontrado em '{self._model_path}'."
            )

        try:
            model_bytes = self._model_path.read_bytes()
            options = vision.FaceDetectorOptions(
                base_options=mp_python.BaseOptions(model_asset_buffer=model_bytes),
                running_mode=vision.RunningMode.VIDEO,
                min_detection_confidence=self._min_confidence,
            )
            self._detector = vision.FaceDetector.create_from_options(options)
        except Exception as exc:
            raise ModelLoadError(
                f"Falha ao inicializar detecção facial: {exc}"
            ) from exc
        return self._detector

    def _detect_primary_face(self, frame_bgr: np.ndarray) -> FaceTarget | None:
        """Run fast downscaled face detection and return the largest detected face."""
        frame_h, frame_w = frame_bgr.shape[:2]
        scale = min(1.0, DETECTION_MAX_WIDTH / float(frame_w))
        small_w = max(64, int(round(frame_w * scale)))
        small_h = max(64, int(round(frame_h * scale)))

        small_bgr = cv2.resize(frame_bgr, (small_w, small_h), interpolation=cv2.INTER_LINEAR)
        small_rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=small_rgb)

        result = self._ensure_detector().detect_for_video(mp_image, self._next_timestamp_ms())
        if not result.detections:
            return None

        best_bbox = max(
            (det.bounding_box for det in result.detections),
            key=lambda bbox: bbox.width * bbox.height,
        )
        center_x = (best_bbox.origin_x + (best_bbox.width * 0.5)) / float(small_w)
        center_y = (best_bbox.origin_y + (best_bbox.height * 0.5)) / float(small_h)
        return FaceTarget(
            center_x=_clamp(center_x, 0.0, 1.0),
            center_y=_clamp(center_y, 0.0, 1.0),
        )

    def _update_smoothed_center(
        self,
        desired_x: float,
        desired_y: float,
        smoothing: float,
    ) -> None:
        """Apply deadzone and exponential moving average to avoid micro-jitter."""
        if not self._has_state:
            self._smooth_x = desired_x
            self._smooth_y = desired_y
            self._has_state = True
            return

        dx = desired_x - self._smooth_x
        dy = desired_y - self._smooth_y
        if abs(dx) < DEADZONE_THRESHOLD and abs(dy) < DEADZONE_THRESHOLD:
            return

        # Higher smoothing slider (0.0..0.95) yields slower, more cinematic camera follow.
        alpha = _clamp(1.0 - smoothing, 0.05, 1.0)
        self._smooth_x += dx * alpha
        self._smooth_y += dy * alpha

    @staticmethod
    def _center_to_crop_offsets(
        center_x: float,
        center_y: float,
        frame_w: int,
        frame_h: int,
        crop_w: int,
        crop_h: int,
    ) -> tuple[float, float]:
        """Convert normalized target center into CropConfig offset_x/offset_y in [-1, 1]."""
        max_x = frame_w - crop_w
        max_y = frame_h - crop_h

        if max_x <= 0:
            offset_x = 0.0
        else:
            desired_left = (center_x * frame_w) - (crop_w * 0.5)
            norm_x = _clamp(desired_left / float(max_x), 0.0, 1.0)
            offset_x = (norm_x * 2.0) - 1.0

        if max_y <= 0:
            offset_y = 0.0
        else:
            desired_top = (center_y * frame_h) - (crop_h * 0.5)
            norm_y = _clamp(desired_top / float(max_y), 0.0, 1.0)
            offset_y = (norm_y * 2.0) - 1.0

        return offset_x, offset_y

    def _next_timestamp_ms(self) -> int:
        now_ms = int(time.perf_counter() * 1000.0)
        if now_ms <= self._last_timestamp_ms:
            now_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = now_ms
        return now_ms
