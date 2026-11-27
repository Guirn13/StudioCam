"""Camera capture adapter encapsulating OpenCV VideoCapture."""

from __future__ import annotations

import platform
from dataclasses import dataclass

import cv2
import numpy as np

from core.exceptions import CameraOpenError, FrameReadError


@dataclass(frozen=True)
class CameraConfig:
    """Immutable configuration for opening a camera stream."""

    device_index: int = 0
    width: int = 1280
    height: int = 720
    target_fps: int = 30


@dataclass(frozen=True)
class CameraDevice:
    """Represents a detected camera device."""

    index: int
    name: str


class CameraCapture:
    """Adapter around cv2.VideoCapture isolating platform-specific camera setup."""

    def __init__(self) -> None:
        self._capture: cv2.VideoCapture | None = None
        self._config: CameraConfig | None = None

    @property
    def config(self) -> CameraConfig | None:
        """Return the active camera configuration, if any."""
        return self._config

    def is_opened(self) -> bool:
        """Return True if the underlying capture device is open."""
        return self._capture is not None and self._capture.isOpened()

    def open(self, config: CameraConfig) -> None:
        """Open and configure the camera device for low-latency capture."""
        self.release()
        capture = self._create_capture(config.device_index)
        if not capture.isOpened():
            capture.release()
            raise CameraOpenError(
                f"Could not open camera index {config.device_index}."
            )

        self._apply_stream_settings(capture, config)
        self._capture = capture
        self._config = config

    def read_frame_rgb(self) -> np.ndarray:
        """Read a single frame from the camera and convert BGR to RGB once."""
        if not self.is_opened() or self._capture is None:
            raise FrameReadError("Camera is not opened.")

        ok, frame_bgr = self._capture.read()
        if not ok or frame_bgr is None:
            raise FrameReadError("Failed to read frame from camera.")

        # Convert BGR -> RGB once here so downstream UI and virtual cam share RGB.
        return cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)

    def release(self) -> None:
        """Release the underlying camera resource."""
        if self._capture is not None:
            self._capture.release()
            self._capture = None
        self._config = None

    def list_available_cameras(self, max_devices: int = 5) -> list[CameraDevice]:
        """Probe indices up to max_devices and return available cameras."""
        devices: list[CameraDevice] = []
        active_index = self._config.device_index if self.is_opened() and self._config else None

        for index in range(max_devices):
            if index == active_index:
                devices.append(CameraDevice(index=index, name=f"Camera {index}"))
                continue

            if self._probe_device(index):
                devices.append(CameraDevice(index=index, name=f"Camera {index}"))

        return devices

    def _create_capture(self, device_index: int) -> cv2.VideoCapture:
        """Open VideoCapture preferring DirectShow on Windows, with MSMF fallback."""
        if platform.system() != "Windows":
            return cv2.VideoCapture(device_index)

        # CAP_DSHOW avoids long startup delays and unstable FPS negotiation on many Windows webcams.
        capture = cv2.VideoCapture(device_index, cv2.CAP_DSHOW)
        if capture.isOpened():
            return capture

        capture.release()
        return cv2.VideoCapture(device_index, cv2.CAP_MSMF)

    def _apply_stream_settings(
        self,
        capture: cv2.VideoCapture,
        config: CameraConfig,
    ) -> None:
        """Force MJPG and minimal buffer size to sustain 720p+ at 30 fps on Windows."""
        # Forcing MJPG prevents USB webcams from falling back to uncompressed YUY2 at 5-10 fps.
        capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, float(config.width))
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, float(config.height))
        capture.set(cv2.CAP_PROP_FPS, float(config.target_fps))
        # Keep driver buffer at 1 frame to reduce preview latency.
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1.0)

    def _probe_device(self, device_index: int) -> bool:
        """Return True if the given camera index can be opened."""
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
        probe = cv2.VideoCapture(device_index, backend)
        try:
            return probe.isOpened()
        finally:
            probe.release()
