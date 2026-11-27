"""QThread capture worker orchestrating core.capture off the UI thread."""

from __future__ import annotations

import threading
import time

import numpy as np
from PySide6.QtCore import QThread, Signal

from core.capture import CameraCapture, CameraConfig
from core.exceptions import WebcamProError

FPS_SAMPLE_INTERVAL_SEC = 0.5
MAX_CONSECUTIVE_READ_ERRORS = 15


class CaptureWorker(QThread):
    """Background Qt thread that reads camera frames and emits RGB arrays."""

    frame_ready = Signal(np.ndarray)
    fps_updated = Signal(float)
    error_occurred = Signal(str)

    def __init__(self, capture: CameraCapture) -> None:
        super().__init__()
        self._capture = capture
        self._config = CameraConfig()
        self._running = False
        self._state_lock = threading.Lock()
        self._ui_busy = False

    def start_capture(self, config: CameraConfig) -> None:
        """Start capturing with the provided camera configuration."""
        self.stop_capture()
        self._config = config
        self._running = True
        with self._state_lock:
            self._ui_busy = False
        self.start()

    def stop_capture(self) -> None:
        """Request a clean stop and wait for the worker thread to finish."""
        self._running = False
        if self.isRunning():
            self.wait(3000)

    def mark_frame_consumed(self) -> None:
        """Signal that the UI finished rendering the last emitted frame."""
        with self._state_lock:
            self._ui_busy = False

    def run(self) -> None:
        """Open the camera and stream frames while dropping stale ones if UI lags."""
        try:
            self._capture.open(self._config)
        except WebcamProError as exc:
            self.error_occurred.emit(str(exc))
            return

        try:
            self._capture_loop()
        finally:
            self._capture.release()
            self.fps_updated.emit(0.0)

    def _capture_loop(self) -> None:
        """Read frames continuously, emitting only when the UI is ready."""
        frame_count = 0
        consecutive_errors = 0
        last_fps_time = time.perf_counter()

        while self._running:
            try:
                frame_rgb = self._capture.read_frame_rgb()
                consecutive_errors = 0
            except WebcamProError as exc:
                consecutive_errors += 1
                if consecutive_errors >= MAX_CONSECUTIVE_READ_ERRORS:
                    self.error_occurred.emit(str(exc))
                    break
                continue

            self._emit_if_ui_ready(frame_rgb)
            frame_count += 1
            frame_count, last_fps_time = self._maybe_emit_fps(
                frame_count, last_fps_time
            )

    def _emit_if_ui_ready(self, frame_rgb: np.ndarray) -> None:
        """Drop the frame when the UI is still rendering to avoid queue buildup."""
        with self._state_lock:
            if self._ui_busy:
                return
            self._ui_busy = True

        self.frame_ready.emit(frame_rgb)

    def _maybe_emit_fps(
        self,
        frame_count: int,
        last_fps_time: float,
    ) -> tuple[int, float]:
        """Emit measured capture FPS once per sampling interval."""
        now = time.perf_counter()
        elapsed = now - last_fps_time
        if elapsed >= FPS_SAMPLE_INTERVAL_SEC:
            self.fps_updated.emit(frame_count / elapsed)
            return 0, now
        return frame_count, last_fps_time
