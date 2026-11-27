"""QThread capture and processing worker orchestrating core modules off the UI thread."""

from __future__ import annotations

import threading
import time

import numpy as np
from PySide6.QtCore import QThread, Signal

from core.capture import CameraCapture, CameraConfig
from core.crop import FrameCropper
from core.exceptions import VirtualCamDriverError, VirtualCamSendError, WebcamProError
from core.output import VirtualCameraOutput
from core.pipeline import FilterPipeline, FilterTiming, convert_bgr_to_rgb

FPS_SAMPLE_INTERVAL_SEC = 0.5
MAX_CONSECUTIVE_READ_ERRORS = 15


class CaptureWorker(QThread):
    """Background Qt thread that reads frames, runs filters + crop, sends to virtual cam, and emits RGB."""

    frame_ready = Signal(np.ndarray)
    metrics_updated = Signal(float, object, float)
    error_occurred = Signal(str)
    virtual_cam_error = Signal(str)

    def __init__(
        self,
        capture: CameraCapture,
        pipeline: FilterPipeline,
        cropper: FrameCropper,
        virtual_cam: VirtualCameraOutput,
    ) -> None:
        super().__init__()
        self._capture = capture
        self._pipeline = pipeline
        self._cropper = cropper
        self._virtual_cam = virtual_cam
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
        """Open the camera and stream processed frames while dropping stale ones."""
        try:
            self._capture.open(self._config)
        except WebcamProError as exc:
            self.error_occurred.emit(str(exc))
            return

        try:
            self._capture_loop()
        finally:
            self._capture.release()
            self.metrics_updated.emit(0.0, (), 0.0)

    def _capture_loop(self) -> None:
        """Read BGR frames, apply filters + crop, convert BGR -> RGB once, send to virtual cam, and emit."""
        frame_count = 0
        consecutive_errors = 0
        last_metrics_time = time.perf_counter()
        latest_timings: tuple[FilterTiming, ...] = ()
        latest_total_ms = 0.0

        while self._running:
            try:
                frame_bgr = self._capture.read_frame_bgr()
                consecutive_errors = 0
            except WebcamProError as exc:
                consecutive_errors += 1
                if consecutive_errors >= MAX_CONSECUTIVE_READ_ERRORS:
                    self.error_occurred.emit(str(exc))
                    break
                continue

            ui_slot_claimed = self._try_claim_ui_slot()
            vcam_active = self._virtual_cam.is_active
            if not ui_slot_claimed and not vcam_active:
                # Skip processing stale frames when neither preview nor virtual cam needs them.
                continue

            result = self._pipeline.process_bgr(frame_bgr)
            cropped_bgr = self._cropper.apply(result.frame_bgr)
            # Single BGR -> RGB conversion shared by both virtual camera and Qt preview.
            frame_rgb = convert_bgr_to_rgb(cropped_bgr)

            if vcam_active:
                self._send_to_virtual_cam(frame_rgb)

            if ui_slot_claimed:
                self.frame_ready.emit(frame_rgb)

            latest_timings = result.timings
            latest_total_ms = result.total_ms
            frame_count += 1
            frame_count, last_metrics_time = self._maybe_emit_metrics(
                frame_count,
                last_metrics_time,
                latest_timings,
                latest_total_ms,
            )

    def _send_to_virtual_cam(self, frame_rgb: np.ndarray) -> None:
        """Forward the final RGB frame to the virtual camera, notifying UI on failure."""
        try:
            self._virtual_cam.send_frame_rgb(frame_rgb)
        except (VirtualCamDriverError, VirtualCamSendError) as exc:
            self.virtual_cam_error.emit(str(exc))

    def _try_claim_ui_slot(self) -> bool:
        """Atomically claim the UI render slot, returning False if UI is still busy."""
        with self._state_lock:
            if self._ui_busy:
                return False
            self._ui_busy = True
            return True

    def _maybe_emit_metrics(
        self,
        frame_count: int,
        last_metrics_time: float,
        timings: tuple[FilterTiming, ...],
        total_ms: float,
    ) -> tuple[int, float]:
        """Emit measured FPS and per-filter durations once per sampling interval."""
        now = time.perf_counter()
        elapsed = now - last_metrics_time
        if elapsed >= FPS_SAMPLE_INTERVAL_SEC:
            self.metrics_updated.emit(frame_count / elapsed, timings, total_ms)
            return 0, now
        return frame_count, last_metrics_time
