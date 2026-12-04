from __future__ import annotations

import threading
import time

import numpy as np
from PySide6.QtCore import QThread, Signal

from core.background import BackgroundProcessor
from core.capture import CameraCapture, CameraConfig
from core.crop import FrameCropper
from core.exceptions import (
    ModelLoadError,
    VirtualCamDriverError,
    VirtualCamSendError,
    WebcamProError,
)
from core.output import VirtualCameraOutput
from core.pipeline import (
    FilterPipeline,
    FilterTiming,
    FrameMetrics,
    PipelineResult,
    convert_bgr_to_rgb,
)

FPS_SAMPLE_INTERVAL_SEC = 0.5
MAX_CONSECUTIVE_READ_ERRORS = 15


class CaptureWorker(QThread):
    frame_ready = Signal(np.ndarray)
    metrics_updated = Signal(object)
    error_occurred = Signal(str)
    virtual_cam_error = Signal(str)
    processing_warning = Signal(str)

    def __init__(
        self,
        capture: CameraCapture,
        pipeline: FilterPipeline,
        cropper: FrameCropper,
        background: BackgroundProcessor,
        virtual_cam: VirtualCameraOutput,
    ) -> None:
        super().__init__()
        self._capture = capture
        self._pipeline = pipeline
        self._cropper = cropper
        self._background = background
        self._virtual_cam = virtual_cam
        self._config = CameraConfig()
        self._running = False
        self._state_lock = threading.Lock()
        self._ui_busy = False
        self._notified_model_error = False

    def start_capture(self, config: CameraConfig) -> None:
        self.stop_capture()
        self._config = config
        self._running = True
        with self._state_lock:
            self._ui_busy = False
        self.start()

    def stop_capture(self, force_on_timeout: bool = False) -> None:
        self._running = False
        if self.isRunning():
            finished = self.wait(5000)
            if not finished and force_on_timeout:
                self.terminate()
                self.wait(1000)

    def mark_frame_consumed(self) -> None:
        with self._state_lock:
            self._ui_busy = False

    def run(self) -> None:
        try:
            self._capture.open(self._config)
        except WebcamProError as exc:
            self.error_occurred.emit(str(exc))
            return

        try:
            self._capture_loop()
        finally:
            self._capture.release()
            self.metrics_updated.emit(FrameMetrics(0.0, (), 0.0, 0.0))

    def _capture_loop(self) -> None:
        frame_count = 0
        consecutive_errors = 0
        last_metrics_time = time.perf_counter()

        while self._running:
            frame_bgr, consecutive_errors = self._read_frame(consecutive_errors)
            if frame_bgr is None:
                if consecutive_errors >= MAX_CONSECUTIVE_READ_ERRORS:
                    break
                continue

            ui_slot_claimed = self._try_claim_ui_slot()
            vcam_active = self._virtual_cam.is_active
            if not ui_slot_claimed and not vcam_active:
                continue

            result = self._run_pipeline(frame_bgr)
            processed_bgr = self._apply_crop_and_background(result.frame_bgr)
            frame_rgb = convert_bgr_to_rgb(processed_bgr)
            self._dispatch_frame(frame_rgb, ui_slot_claimed, vcam_active)

            frame_count += 1
            frame_count, last_metrics_time = self._maybe_emit_metrics(
                frame_count,
                last_metrics_time,
                result.timings,
                result.total_ms,
                self._background.last_elapsed_ms,
            )

    def _read_frame(self, consecutive_errors: int) -> tuple[np.ndarray | None, int]:
        try:
            return self._capture.read_frame_bgr(), 0
        except WebcamProError as exc:
            next_errors = consecutive_errors + 1
            if next_errors >= MAX_CONSECUTIVE_READ_ERRORS:
                self.error_occurred.emit(str(exc))
            return None, next_errors

    def _run_pipeline(self, frame_bgr: np.ndarray) -> PipelineResult:
        try:
            return self._pipeline.process_bgr(frame_bgr)
        except ModelLoadError as exc:
            if not self._notified_model_error:
                self._notified_model_error = True
                self.processing_warning.emit(str(exc))
            return PipelineResult(frame_bgr=frame_bgr, timings=(), total_ms=0.0)

    def _apply_crop_and_background(self, frame_bgr: np.ndarray) -> np.ndarray:
        try:
            cropped_bgr = self._cropper.apply(frame_bgr)
            final_bgr = self._background.apply(cropped_bgr)
            self._notified_model_error = False
            return final_bgr
        except ModelLoadError as exc:
            if not self._notified_model_error:
                self._notified_model_error = True
                self.processing_warning.emit(str(exc))
            return frame_bgr

    def _dispatch_frame(
        self,
        frame_rgb: np.ndarray,
        ui_slot_claimed: bool,
        vcam_active: bool,
    ) -> None:
        if vcam_active:
            self._send_to_virtual_cam(frame_rgb)
        if ui_slot_claimed:
            self.frame_ready.emit(frame_rgb)

    def _send_to_virtual_cam(self, frame_rgb: np.ndarray) -> None:
        try:
            self._virtual_cam.send_frame_rgb(frame_rgb)
        except (VirtualCamDriverError, VirtualCamSendError) as exc:
            self.virtual_cam_error.emit(str(exc))

    def _try_claim_ui_slot(self) -> bool:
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
        background_ms: float,
    ) -> tuple[int, float]:
        now = time.perf_counter()
        elapsed = now - last_metrics_time
        if elapsed >= FPS_SAMPLE_INTERVAL_SEC:
            metrics = FrameMetrics(
                fps=frame_count / elapsed,
                timings=timings,
                total_ms=total_ms,
                background_ms=background_ms,
            )
            self.metrics_updated.emit(metrics)
            return 0, now
        return frame_count, last_metrics_time
