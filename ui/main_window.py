"""Main application window for WebcamPro."""

from __future__ import annotations

import numpy as np
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.capture import CameraCapture, CameraConfig
from ui.capture_worker import CaptureWorker
from ui.preview_widget import PreviewWidget

RESOLUTIONS: tuple[tuple[str, tuple[int, int]], ...] = (
    ("640x480 (480p)", (640, 480)),
    ("1280x720 (720p)", (1280, 720)),
    ("1920x1080 (1080p)", (1920, 1080)),
)
FPS_OPTIONS: tuple[int, ...] = (15, 30, 60)


class MainWindow(QMainWindow):
    """Top-level window hosting camera controls and live preview."""

    def __init__(self, capture: CameraCapture) -> None:
        super().__init__()
        self._capture = capture
        self._worker = CaptureWorker(capture=self._capture)
        self._is_populating_controls = False

        self.setWindowTitle("WebcamPro")
        self.resize(1024, 640)

        self._camera_combo = QComboBox()
        self._resolution_combo = QComboBox()
        self._fps_combo = QComboBox()
        self._refresh_button = QPushButton("Atualizar")
        self._fps_label = QLabel("FPS: --")
        self._preview = PreviewWidget()

        self._build_layout()
        self._populate_static_selectors()
        self._connect_signals()
        self._refresh_cameras()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Stop the background capture thread cleanly before exiting."""
        self._worker.stop_capture()
        super().closeEvent(event)

    def _build_layout(self) -> None:
        """Assemble the top control bar and central preview area."""
        controls_layout = QHBoxLayout()
        controls_layout.addWidget(QLabel("Câmera:"))
        controls_layout.addWidget(self._camera_combo)
        controls_layout.addWidget(self._refresh_button)
        controls_layout.addSpacing(12)
        controls_layout.addWidget(QLabel("Resolução:"))
        controls_layout.addWidget(self._resolution_combo)
        controls_layout.addSpacing(12)
        controls_layout.addWidget(QLabel("FPS:"))
        controls_layout.addWidget(self._fps_combo)
        controls_layout.addStretch()
        controls_layout.addWidget(self._fps_label)

        root_layout = QVBoxLayout()
        root_layout.addLayout(controls_layout)
        root_layout.addWidget(self._preview, stretch=1)

        container = QWidget()
        container.setLayout(root_layout)
        self.setCentralWidget(container)
        self.statusBar().showMessage("Pronto")

    def _populate_static_selectors(self) -> None:
        """Populate resolution and FPS dropdowns with default 720p @ 30 fps."""
        self._is_populating_controls = True
        try:
            for label, size in RESOLUTIONS:
                self._resolution_combo.addItem(label, userData=size)
            self._resolution_combo.setCurrentIndex(1)

            for fps in FPS_OPTIONS:
                self._fps_combo.addItem(f"{fps} fps", userData=fps)
            self._fps_combo.setCurrentIndex(1)
        finally:
            self._is_populating_controls = False

    def _connect_signals(self) -> None:
        """Wire UI controls and background capture worker signals."""
        self._camera_combo.currentIndexChanged.connect(self._restart_stream)
        self._resolution_combo.currentIndexChanged.connect(self._restart_stream)
        self._fps_combo.currentIndexChanged.connect(self._restart_stream)
        self._refresh_button.clicked.connect(self._refresh_cameras)

        self._worker.frame_ready.connect(self._on_frame_ready)
        self._worker.fps_updated.connect(self._on_fps_updated)
        self._worker.error_occurred.connect(self._on_capture_error)

    def _refresh_cameras(self) -> None:
        """Detect available cameras and start streaming from the first one."""
        self._worker.stop_capture()
        devices = self._capture.list_available_cameras()

        self._is_populating_controls = True
        try:
            self._camera_combo.clear()
            for device in devices:
                self._camera_combo.addItem(device.name, userData=device.index)
        finally:
            self._is_populating_controls = False

        if not devices:
            self._preview.clear_preview("Nenhuma câmera encontrada")
            self.statusBar().showMessage("Nenhuma câmera detectada.")
            return

        self._restart_stream()

    def _restart_stream(self) -> None:
        """Restart the capture worker with the currently selected settings."""
        if self._is_populating_controls or self._camera_combo.count() == 0:
            return

        device_index = self._camera_combo.currentData()
        resolution = self._resolution_combo.currentData()
        target_fps = self._fps_combo.currentData()
        if device_index is None or resolution is None or target_fps is None:
            return

        width, height = resolution
        config = CameraConfig(
            device_index=int(device_index),
            width=int(width),
            height=int(height),
            target_fps=int(target_fps),
        )
        self.statusBar().showMessage(
            f"Conectando Câmera {config.device_index} ({config.width}x{config.height} @ {config.target_fps} fps)..."
        )
        self._worker.start_capture(config)

    def _on_frame_ready(self, frame_rgb: np.ndarray) -> None:
        """Render the incoming RGB frame and release the worker gate."""
        try:
            self._preview.update_frame(frame_rgb)
        finally:
            self._worker.mark_frame_consumed()

    def _on_fps_updated(self, fps: float) -> None:
        """Update the live FPS readout."""
        self._fps_label.setText(f"FPS: {fps:.1f}" if fps > 0 else "FPS: --")
        if fps > 0 and self._capture.config is not None:
            cfg = self._capture.config
            self.statusBar().showMessage(
                f"Câmera {cfg.device_index} ativa — {cfg.width}x{cfg.height} @ {fps:.1f} fps"
            )

    def _on_capture_error(self, message: str) -> None:
        """Display a friendly error message when camera capture fails."""
        self._preview.clear_preview(f"Erro na câmera:\n{message}")
        self.statusBar().showMessage(f"Erro: {message}")
