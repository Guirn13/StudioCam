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
        self._actual_size: tuple[int, int] = (0, 0)

    @property
    def config(self) -> CameraConfig | None:
        """Return the active camera configuration, if any."""
        return self._config

    @property
    def actual_size(self) -> tuple[int, int]:
        """Return the actual (width, height) negotiated by the camera driver."""
        return self._actual_size

    def is_opened(self) -> bool:
        """Return True if the underlying capture device is open."""
        return self._capture is not None and self._capture.isOpened()

    def open(self, config: CameraConfig) -> None:
        """Open and configure the camera device, choosing the backend that best meets resolution."""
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
        """Open the native OS camera properties dialog (focus, exposure, sharpness) if supported."""
        if not self.is_opened() or self._capture is None:
            return False
        # CAP_PROP_SETTINGS triggers the Windows DirectShow property page.
        return bool(self._capture.set(cv2.CAP_PROP_SETTINGS, 1.0))

    def read_frame_bgr(self) -> np.ndarray:
        """Read a single raw BGR frame from the camera."""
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
        """Release the underlying camera resource."""
        if self._capture is not None:
            self._capture.release()
            self._capture = None
        self._config = None
        self._actual_size = (0, 0)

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

    def _open_best_backend(self, config: CameraConfig) -> cv2.VideoCapture | None:
        """Try DirectShow first on Windows, falling back to MSMF if resolution was downgraded."""
        if platform.system() != "Windows":
            cap = cv2.VideoCapture(config.device_index)
            if cap.isOpened():
                self._apply_stream_settings(cap, config)
            return cap

        dshow = cv2.VideoCapture(config.device_index, cv2.CAP_DSHOW)
        if dshow.isOpened():
            self._apply_stream_settings(dshow, config)
            dshow_w, dshow_h = self._read_negotiated_size(dshow)
            if dshow_w >= config.width and dshow_h >= config.height:
                return dshow

            # Some Windows UVC drivers refuse 720p/1080p under DSHOW but deliver full HD under MSMF.
            msmf = cv2.VideoCapture(config.device_index, cv2.CAP_MSMF)
            if msmf.isOpened():
                self._apply_stream_settings(msmf, config)
                msmf_w, msmf_h = self._read_negotiated_size(msmf)
                if (msmf_w * msmf_h) > (dshow_w * dshow_h):
                    dshow.release()
                    return msmf
                msmf.release()
            return dshow

        dshow.release()
        msmf = cv2.VideoCapture(config.device_index, cv2.CAP_MSMF)
        if msmf.isOpened():
            self._apply_stream_settings(msmf, config)
        return msmf

    def _apply_stream_settings(
        self,
        capture: cv2.VideoCapture,
        config: CameraConfig,
    ) -> None:
        """Force MJPG and minimal buffer size to sustain crisp 720p/1080p at 30 fps on Windows."""
        # Setting MJPG before and repeating resolution handles DirectShow driver quirks.
        capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, float(config.width))
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, float(config.height))
        capture.set(cv2.CAP_PROP_FPS, float(config.target_fps))
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1.0)

    @staticmethod
    def _read_negotiated_size(capture: cv2.VideoCapture) -> tuple[int, int]:
        """Read the actual frame width and height reported by the capture driver."""
        width = int(round(capture.get(cv2.CAP_PROP_FRAME_WIDTH)))
        height = int(round(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        return max(0, width), max(0, height)

    def _probe_device(self, device_index: int) -> bool:
        """Return True if the given camera index can be opened."""
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
        probe = cv2.VideoCapture(device_index, backend)
        try:
            return probe.isOpened()
        finally:
            probe.release()
