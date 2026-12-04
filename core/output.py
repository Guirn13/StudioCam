from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Callable, Protocol

import numpy as np
import pyvirtualcam

from core.exceptions import VirtualCamDriverError, VirtualCamSendError


class VirtualCamHandle(Protocol):
    @property
    def device(self) -> str: ...

    def send(self, frame: np.ndarray) -> None: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class VirtualCameraConfig:
    width: int
    height: int
    fps: int = 30
    backend: str | None = None


CameraFactory = Callable[..., VirtualCamHandle]


def _default_camera_factory(**kwargs: Any) -> VirtualCamHandle:
    return pyvirtualcam.Camera(**kwargs)


class VirtualCameraOutput:
    def __init__(
        self,
        camera_factory: CameraFactory | None = None,
    ) -> None:
        self._camera_factory: CameraFactory = camera_factory or _default_camera_factory
        self._camera: VirtualCamHandle | None = None
        self._config: VirtualCameraConfig | None = None
        self._lock = threading.Lock()

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._camera is not None

    @property
    def device_name(self) -> str:
        with self._lock:
            return self._camera.device if self._camera is not None else ""

    @property
    def config(self) -> VirtualCameraConfig | None:
        with self._lock:
            return self._config

    def start(self, config: VirtualCameraConfig) -> str:
        with self._lock:
            self._close_locked()
            self._open_locked(config)
            if self._camera is None:
                raise VirtualCamDriverError("Câmera virtual não inicializada.")
            return self._camera.device

    def stop(self) -> None:
        with self._lock:
            self._close_locked()

    def send_frame_rgb(self, frame_rgb: np.ndarray) -> None:
        with self._lock:
            if self._camera is None or self._config is None:
                return

            frame_h, frame_w = frame_rgb.shape[:2]
            self._reopen_if_resized_locked(frame_w, frame_h)
            if self._camera is None:
                return

            contiguous_rgb = np.ascontiguousarray(frame_rgb)
            try:
                self._camera.send(contiguous_rgb)
            except (RuntimeError, ValueError, OSError) as exc:
                self._close_locked()
                raise VirtualCamSendError(
                    f"Falha ao enviar frame para a câmera virtual: {exc}"
                ) from exc

    def _reopen_if_resized_locked(self, frame_w: int, frame_h: int) -> None:
        if self._config is None:
            return
        if frame_w == self._config.width and frame_h == self._config.height:
            return
        updated_config = VirtualCameraConfig(
            width=frame_w,
            height=frame_h,
            fps=self._config.fps,
            backend=self._config.backend,
        )
        self._close_locked()
        self._open_locked(updated_config)

    def _open_locked(self, config: VirtualCameraConfig) -> None:
        kwargs: dict[str, Any] = {
            "width": config.width,
            "height": config.height,
            "fps": config.fps,
            "fmt": pyvirtualcam.PixelFormat.RGB,
        }
        if config.backend is not None:
            kwargs["backend"] = config.backend

        try:
            self._camera = self._camera_factory(**kwargs)
            self._config = config
        except (RuntimeError, OSError, ValueError) as exc:
            self._camera = None
            self._config = None
            raise VirtualCamDriverError(
                "Driver de câmera virtual não encontrado ou indisponível. "
                "Instale o OBS Studio e clique em 'Iniciar Câmera Virtual' ao menos "
                f"uma vez para registrar o driver no Windows. (Detalhe: {exc})"
            ) from exc

    def _close_locked(self) -> None:
        if self._camera is not None:
            try:
                self._camera.close()
            finally:
                self._camera = None
                self._config = None
