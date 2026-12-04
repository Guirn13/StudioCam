from __future__ import annotations

import platform
from dataclasses import dataclass

import cv2
import numpy as np

from core.exceptions import CameraOpenError, FrameReadError


@dataclass(frozen=True)
class CameraConfig:
    device_index: int = 0
    width: int = 1280
    height: int = 720
    target_fps: int = 30


@dataclass(frozen=True)
class CameraDevice:
    index: int
    name: str


class CameraCapture:
    def __init__(self) -> None:
        self._capture: cv2.VideoCapture | None = None
        self._config: CameraConfig | None = None
        self._actual_size: tuple[int, int] = (0, 0)

    @property
    def config(self) -> CameraConfig | None:
        return self._config

    @property
    def actual_size(self) -> tuple[int, int]:
        return self._actual_size

    def is_opened(self) -> bool:
        return self._capture is not None and self._capture.isOpened()

    def open(self, config: CameraConfig) -> None:
        self.release()
        capture = self._open_best_backend(config)
        if capture is None or not capture.isOpened():
            if capture is not None:
                capture.release()
            raise CameraOpenError(
                f"Could not open camera index {config.device_index}."
            )

        self._capture = capture
        self._config = config
        self._actual_size = self._read_negotiated_size(capture)

    def open_driver_settings(self) -> bool:
        if not self.is_opened() or self._capture is None:
            return False
        return bool(self._capture.set(cv2.CAP_PROP_SETTINGS, 1.0))

    def read_frame_bgr(self) -> np.ndarray:
        if not self.is_opened() or self._capture is None:
            raise FrameReadError("Camera is not opened.")

        ok, frame_bgr = self._capture.read()
        if not ok or frame_bgr is None:
            raise FrameReadError("Failed to read frame from camera.")

        h, w = frame_bgr.shape[:2]
        if (w, h) != self._actual_size:
            self._actual_size = (w, h)
        return frame_bgr

    def release(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None
        self._config = None
        self._actual_size = (0, 0)

    def list_available_cameras(self, max_devices: int = 5) -> list[CameraDevice]:
        devices: list[CameraDevice] = []
        active_index = self._config.device_index if self.is_opened() and self._config else None

        for index in range(max_devices):
            if index == active_index or self._probe_device(index):
                devices.append(CameraDevice(index=index, name=f"Camera {index}"))

        return devices

    def _open_best_backend(self, config: CameraConfig) -> cv2.VideoCapture | None:
        if platform.system() == "Windows":
            return self._open_windows_backend(config)
        capture = cv2.VideoCapture(config.device_index)
        if capture.isOpened():
            self._apply_stream_settings(capture, config)
        return capture

    def _open_windows_backend(self, config: CameraConfig) -> cv2.VideoCapture | None:
        dshow = cv2.VideoCapture(config.device_index, cv2.CAP_DSHOW)
        if dshow.isOpened():
            self._apply_stream_settings(dshow, config)
            dshow_w, dshow_h = self._read_negotiated_size(dshow)
            if dshow_w >= config.width and dshow_h >= config.height:
                return dshow

            msmf = self._open_backend(config, cv2.CAP_MSMF)
            if msmf.isOpened():
                msmf_w, msmf_h = self._read_negotiated_size(msmf)
                if (msmf_w * msmf_h) > (dshow_w * dshow_h):
                    dshow.release()
                    return msmf
            msmf.release()
            return dshow

        dshow.release()
        return self._open_backend(config, cv2.CAP_MSMF)

    def _open_backend(self, config: CameraConfig, backend: int) -> cv2.VideoCapture:
        capture = cv2.VideoCapture(config.device_index, backend)
        if capture.isOpened():
            self._apply_stream_settings(capture, config)
        return capture

    def _apply_stream_settings(
        self,
        capture: cv2.VideoCapture,
        config: CameraConfig,
    ) -> None:
        capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, float(config.width))
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, float(config.height))
        capture.set(cv2.CAP_PROP_FPS, float(config.target_fps))
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1.0)

    @staticmethod
    def _read_negotiated_size(capture: cv2.VideoCapture) -> tuple[int, int]:
        width = int(round(capture.get(cv2.CAP_PROP_FRAME_WIDTH)))
        height = int(round(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        return max(0, width), max(0, height)

    def _probe_device(self, device_index: int) -> bool:
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
        probe = cv2.VideoCapture(device_index, backend)
        try:
            return probe.isOpened()
        finally:
            probe.release()
