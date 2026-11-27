"""Main application window for WebcamPro."""

from __future__ import annotations

import numpy as np
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.capture import CameraCapture, CameraConfig
from core.crop import CropConfig, FrameCropper
from core.exceptions import VirtualCamDriverError
from core.output import VirtualCameraConfig, VirtualCameraOutput
from core.pipeline import FilterPipeline, FilterTiming
from ui.capture_worker import CaptureWorker
from ui.controls_panel import ControlsPanel
from ui.preview_widget import PreviewWidget

RESOLUTIONS: tuple[tuple[str, tuple[int, int]], ...] = (
    ("640x480 (480p)", (640, 480)),
    ("1280x720 (720p)", (1280, 720)),
    ("1920x1080 (1080p)", (1920, 1080)),
)
FPS_OPTIONS: tuple[int, ...] = (15, 30, 60)


class MainWindow(QMainWindow):
    """Top-level window hosting camera controls, virtual cam output, filter/crop panel, and preview."""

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
        self._worker = CaptureWorker(
            capture=self._capture,
            pipeline=self._pipeline,
            cropper=self._cropper,
            virtual_cam=self._virtual_cam,
        )
        self._is_populating_controls = False

        self.setWindowTitle("WebcamPro")
        self.resize(1280, 720)

        self._camera_combo = QComboBox()
        self._resolution_combo = QComboBox()
        self._fps_combo = QComboBox()
        self._refresh_button = QPushButton("Atualizar")
        self._vcam_button = QPushButton("Iniciar Câmera Virtual")
        self._vcam_status_label = QLabel("● Câmera Virtual: Parada")
        self._fps_label = QLabel("FPS: --")
        self._preview = PreviewWidget()
        self._controls_panel = ControlsPanel(
            filters=self._pipeline.filters,
            initial_crop=self._cropper.config,
        )

        self._build_layout()
        self._populate_static_selectors()
        self._update_virtual_cam_ui(active=False)
        self._connect_signals()
        self._refresh_cameras()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Stop the background worker and release virtual camera before exiting."""
        self._worker.stop_capture()
        self._virtual_cam.stop()
        super().closeEvent(event)

    def _build_layout(self) -> None:
        """Assemble the top control bar, central preview, and right controls panel."""
        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("Câmera:"))
        top_bar.addWidget(self._camera_combo)
        top_bar.addWidget(self._refresh_button)
        top_bar.addSpacing(10)
        top_bar.addWidget(QLabel("Captura:"))
        top_bar.addWidget(self._resolution_combo)
        top_bar.addSpacing(10)
        top_bar.addWidget(QLabel("FPS:"))
        top_bar.addWidget(self._fps_combo)
        top_bar.addSpacing(16)
        top_bar.addWidget(self._vcam_button)
        top_bar.addWidget(self._vcam_status_label)
        top_bar.addStretch()
        top_bar.addWidget(self._fps_label)

        content_layout = QHBoxLayout()
        content_layout.addWidget(self._preview, stretch=1)
        content_layout.addWidget(self._controls_panel)

        root_layout = QVBoxLayout()
        root_layout.addLayout(top_bar)
        root_layout.addLayout(content_layout, stretch=1)

        container = QWidget()
        container.setLayout(root_layout)
        self.setCentralWidget(container)
        self.statusBar().showMessage("Pronto")

    def _populate_static_selectors(self) -> None:
        """Populate capture resolution and FPS dropdowns with default 720p @ 30 fps."""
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
        """Wire camera controls, virtual camera toggle, filter/crop panel, and worker signals."""
        self._camera_combo.currentIndexChanged.connect(self._restart_stream)
        self._resolution_combo.currentIndexChanged.connect(self._restart_stream)
        self._fps_combo.currentIndexChanged.connect(self._restart_stream)
        self._refresh_button.clicked.connect(self._refresh_cameras)
        self._vcam_button.clicked.connect(self._toggle_virtual_camera)

        self._controls_panel.filter_toggled.connect(self._pipeline.set_filter_enabled)
        self._controls_panel.parameter_changed.connect(
            self._pipeline.set_filter_parameter
        )
        self._controls_panel.compare_pressed_changed.connect(
            self._pipeline.set_bypass
        )
        self._controls_panel.crop_config_changed.connect(self._on_crop_config_changed)

        self._worker.frame_ready.connect(self._on_frame_ready)
        self._worker.metrics_updated.connect(self._on_metrics_updated)
        self._worker.error_occurred.connect(self._on_capture_error)
        self._worker.virtual_cam_error.connect(self._on_virtual_cam_error)

    def _toggle_virtual_camera(self) -> None:
        """Start or stop the pyvirtualcam output stream."""
        if self._virtual_cam.is_active:
            self._virtual_cam.stop()
            self._update_virtual_cam_ui(active=False)
            self.statusBar().showMessage("Câmera virtual parada.")
            return

        out_w, out_h = self._cropper.get_output_size()
        target_fps = int(self._fps_combo.currentData() or 30)
        config = VirtualCameraConfig(width=out_w, height=out_h, fps=target_fps)

        try:
            device_name = self._virtual_cam.start(config)
        except VirtualCamDriverError as exc:
            self._update_virtual_cam_ui(active=False, error_state=True)
            self.statusBar().showMessage("Erro ao iniciar câmera virtual.")
            QMessageBox.warning(self, "Câmera Virtual Indisponível", str(exc))
            return

        self._update_virtual_cam_ui(active=True, device_name=device_name)
        self.statusBar().showMessage(
            f"Câmera virtual ativa em '{device_name}' ({out_w}x{out_h} @ {target_fps} fps)."
        )

    def _update_virtual_cam_ui(
        self,
        active: bool,
        device_name: str = "",
        error_state: bool = False,
    ) -> None:
        """Synchronize the virtual camera button text and colored status indicator."""
        if active:
            self._vcam_button.setText("Parar Câmera Virtual")
            label = f"● Ativa ({device_name})" if device_name else "● Câmera Virtual: Ativa"
            self._vcam_status_label.setText(label)
            self._vcam_status_label.setStyleSheet("color: #16a34a; font-weight: bold;")
            return

        self._vcam_button.setText("Iniciar Câmera Virtual")
        if error_state:
            self._vcam_status_label.setText("● Driver indisponível")
            self._vcam_status_label.setStyleSheet("color: #dc2626; font-weight: bold;")
        else:
            self._vcam_status_label.setText("● Câmera Virtual: Parada")
            self._vcam_status_label.setStyleSheet("color: #6b7280;")

    def _on_virtual_cam_error(self, message: str) -> None:
        """Handle runtime virtual camera failures raised from the worker thread."""
        self._update_virtual_cam_ui(active=False, error_state=True)
        self.statusBar().showMessage(f"Erro câmera virtual: {message}")
        QMessageBox.warning(self, "Erro na Câmera Virtual", message)

    def _on_crop_config_changed(self, config: CropConfig) -> None:
        """Update the thread-safe cropper configuration."""
        self._cropper.set_config(config)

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

    def _on_metrics_updated(
        self,
        fps: float,
        timings: tuple[FilterTiming, ...],
        total_ms: float,
    ) -> None:
        """Update FPS readout, per-filter timings, and status bar."""
        self._fps_label.setText(f"FPS: {fps:.1f}" if fps > 0 else "FPS: --")
        self._controls_panel.update_timings(timings, total_ms)
        if fps > 0 and self._capture.config is not None:
            cfg = self._capture.config
            out_w, out_h = self._cropper.get_output_size()
            self.statusBar().showMessage(
                f"Câmera {cfg.device_index} ({cfg.width}x{cfg.height}) → Saída {out_w}x{out_h} @ {fps:.1f} fps | Filtros: {total_ms:.1f} ms"
            )

    def _on_capture_error(self, message: str) -> None:
        """Display a friendly error message when camera capture fails."""
        self._preview.clear_preview(f"Erro na câmera:\n{message}")
        self.statusBar().showMessage(f"Erro: {message}")
