"""Main application window for WebcamPro."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QSettings, QSize
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.background import BackgroundConfig, BackgroundProcessor
from core.capture import CameraCapture, CameraConfig
from core.crop import CropConfig, FrameCropper
from core.exceptions import (
    BackgroundImageError,
    InvalidPresetError,
    PresetNotFoundError,
    VirtualCamDriverError,
)
from core.output import VirtualCameraConfig, VirtualCameraOutput
from core.pipeline import FilterPipeline, FilterTiming
from core.presets_repo import Preset, PresetRepository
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
    """Top-level window hosting camera controls, virtual cam, presets, and preview."""

    def __init__(
        self,
        capture: CameraCapture,
        pipeline: FilterPipeline,
        cropper: FrameCropper,
        background: BackgroundProcessor,
        virtual_cam: VirtualCameraOutput,
        preset_repo: PresetRepository,
    ) -> None:
        super().__init__()
        self._capture = capture
        self._pipeline = pipeline
        self._cropper = cropper
        self._background = background
        self._virtual_cam = virtual_cam
        self._preset_repo = preset_repo
        self._settings = QSettings("WebcamPro", "WebcamPro")
        self._worker = CaptureWorker(
            capture=self._capture,
            pipeline=self._pipeline,
            cropper=self._cropper,
            background=self._background,
            virtual_cam=self._virtual_cam,
        )
        self._is_populating_controls = False

        self.setWindowTitle("WebcamPro")
        self._restore_window_size()

        self._camera_combo = QComboBox()
        self._resolution_combo = QComboBox()
        self._fps_combo = QComboBox()
        self._refresh_button = QPushButton("Atualizar")
        self._driver_settings_button = QPushButton("Config. Câmera")
        self._vcam_button = QPushButton("Iniciar Câmera Virtual")
        self._vcam_status_label = QLabel("● Câmera Virtual: Parada")
        self._fps_label = QLabel("FPS: --")
        self._preview = PreviewWidget()
        self._controls_panel = ControlsPanel(
            filters=self._pipeline.filters,
            initial_crop=self._cropper.config,
            initial_background=self._background.config,
        )

        self._build_layout()
        self._populate_static_selectors()
        self._update_virtual_cam_ui(active=False)
        self._connect_signals()
        self._load_initial_presets()
        self._refresh_cameras()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Persist user preferences, stop worker, and release vision/virtual camera resources."""
        self._save_preferences()
        self._worker.stop_capture(force_on_timeout=True)
        self._cropper.close()
        self._background.close()
        self._virtual_cam.stop()
        super().closeEvent(event)

    def _build_layout(self) -> None:
        """Assemble the top control bar, central preview, and right controls panel."""
        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("Câmera:"))
        top_bar.addWidget(self._camera_combo)
        top_bar.addWidget(self._refresh_button)
        top_bar.addWidget(self._driver_settings_button)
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
        """Wire camera, virtual cam, presets, filters, crop, and worker signals."""
        self._camera_combo.currentIndexChanged.connect(self._restart_stream)
        self._resolution_combo.currentIndexChanged.connect(self._restart_stream)
        self._fps_combo.currentIndexChanged.connect(self._restart_stream)
        self._refresh_button.clicked.connect(self._refresh_cameras)
        self._driver_settings_button.clicked.connect(self._open_camera_driver_settings)
        self._vcam_button.clicked.connect(self._toggle_virtual_camera)

        self._controls_panel.filter_toggled.connect(self._pipeline.set_filter_enabled)
        self._controls_panel.parameter_changed.connect(
            self._pipeline.set_filter_parameter
        )
        self._controls_panel.compare_pressed_changed.connect(self._on_compare_changed)
        self._controls_panel.crop_config_changed.connect(self._on_crop_config_changed)
        self._controls_panel.background_config_changed.connect(
            self._on_background_config_changed
        )
        self._controls_panel.background_image_browse_requested.connect(
            self._browse_background_image
        )

        self._controls_panel.preset_selected.connect(self._apply_preset_by_name)
        self._controls_panel.preset_save_requested.connect(self._save_current_preset)
        self._controls_panel.preset_new_requested.connect(self._create_new_preset)
        self._controls_panel.preset_rename_requested.connect(self._rename_current_preset)
        self._controls_panel.preset_delete_requested.connect(self._delete_current_preset)
        self._controls_panel.preset_import_requested.connect(self._import_preset)
        self._controls_panel.preset_export_requested.connect(self._export_current_preset)

        self._worker.frame_ready.connect(self._on_frame_ready)
        self._worker.metrics_updated.connect(self._on_metrics_updated)
        self._worker.error_occurred.connect(self._on_capture_error)
        self._worker.virtual_cam_error.connect(self._on_virtual_cam_error)
        self._worker.processing_warning.connect(self._on_processing_warning)

    def _restore_window_size(self) -> None:
        """Restore the last saved window size from QSettings."""
        saved_size = self._settings.value("window_size")
        if isinstance(saved_size, QSize) and saved_size.isValid():
            self.resize(saved_size)
        else:
            self.resize(1280, 720)

    def _save_preferences(self) -> None:
        """Save window size, last selected camera index, and last preset name."""
        self._settings.setValue("window_size", self.size())
        camera_data = self._camera_combo.currentData()
        if camera_data is not None:
            self._settings.setValue("last_camera_index", int(camera_data))
        preset_name = self._controls_panel.current_preset_name
        if preset_name:
            self._settings.setValue("last_preset_name", preset_name)

    def _load_initial_presets(self) -> None:
        """Populate preset dropdown and restore the last used preset."""
        names = self._preset_repo.list_presets()
        if not names:
            return
        last_preset = str(self._settings.value("last_preset_name", "") or "")
        selected = last_preset if last_preset in names else names[0]
        self._controls_panel.set_preset_list(names, selected=selected)
        self._apply_preset_by_name(selected)

    def _apply_preset_by_name(self, name: str) -> None:
        """Load a preset from the repository and apply it to pipeline, cropper, and UI."""
        try:
            preset = self._preset_repo.load(name)
        except (PresetNotFoundError, InvalidPresetError) as exc:
            QMessageBox.warning(self, "Erro ao Carregar Preset", str(exc))
            return

        self._pipeline.apply_dict(preset.filters)
        self._cropper.set_config(preset.crop)
        applied_bg = preset.background
        try:
            self._background.set_config(applied_bg)
        except BackgroundImageError as exc:
            applied_bg = BackgroundConfig(
                mode="none",
                blur_strength=preset.background.blur_strength,
                image_path="",
                edge_softness=preset.background.edge_softness,
            )
            self._background.set_config(applied_bg)
            self.statusBar().showMessage(f"Aviso do preset: {exc}")

        self._controls_panel.sync_from_state(
            self._pipeline.filters,
            preset.crop,
            applied_bg,
        )
        self._settings.setValue("last_preset_name", preset.name)
        self.statusBar().showMessage(f"Preset '{preset.name}' carregado.")

    def _capture_current_preset(self, name: str) -> Preset:
        """Snapshot the active pipeline, cropper, and background state into a Preset object."""
        return Preset(
            name=name,
            filters=self._pipeline.to_dict(),
            crop=self._cropper.config,
            background=self._background.config,
        )

    def _save_current_preset(self) -> None:
        """Overwrite the selected preset with the current settings."""
        name = self._controls_panel.current_preset_name
        if not name:
            self._create_new_preset()
            return
        try:
            self._preset_repo.save(self._capture_current_preset(name))
        except InvalidPresetError as exc:
            QMessageBox.warning(self, "Erro ao Salvar Preset", str(exc))
            return
        self.statusBar().showMessage(f"Preset '{name}' salvo.")

    def _create_new_preset(self) -> None:
        """Prompt for a preset name and save the current settings as a new preset."""
        name, ok = QInputDialog.getText(self, "Novo Preset", "Nome do preset:")
        if not ok or not name.strip():
            return
        clean_name = name.strip()
        try:
            self._preset_repo.save(self._capture_current_preset(clean_name))
        except InvalidPresetError as exc:
            QMessageBox.warning(self, "Nome Inválido", str(exc))
            return
        self._controls_panel.set_preset_list(
            self._preset_repo.list_presets(), selected=clean_name
        )
        self.statusBar().showMessage(f"Preset '{clean_name}' criado.")

    def _rename_current_preset(self) -> None:
        """Prompt for a new name and rename the selected preset."""
        old_name = self._controls_panel.current_preset_name
        if not old_name:
            return
        new_name, ok = QInputDialog.getText(
            self, "Renomear Preset", "Novo nome:", text=old_name
        )
        if not ok or not new_name.strip() or new_name.strip() == old_name:
            return
        try:
            renamed = self._preset_repo.rename(old_name, new_name.strip())
        except (PresetNotFoundError, InvalidPresetError) as exc:
            QMessageBox.warning(self, "Erro ao Renomear", str(exc))
            return
        self._controls_panel.set_preset_list(
            self._preset_repo.list_presets(), selected=renamed.name
        )
        self.statusBar().showMessage(f"Preset renomeado para '{renamed.name}'.")

    def _delete_current_preset(self) -> None:
        """Confirm and delete the currently selected preset."""
        name = self._controls_panel.current_preset_name
        if not name:
            return
        reply = QMessageBox.question(
            self,
            "Excluir Preset",
            f"Tem certeza que deseja excluir o preset '{name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._preset_repo.delete(name)
        except (PresetNotFoundError, InvalidPresetError) as exc:
            QMessageBox.warning(self, "Erro ao Excluir", str(exc))
            return

        remaining = self._preset_repo.list_presets()
        next_selected = remaining[0] if remaining else ""
        self._controls_panel.set_preset_list(remaining, selected=next_selected)
        if next_selected:
            self._apply_preset_by_name(next_selected)
        self.statusBar().showMessage(f"Preset '{name}' excluído.")

    def _import_preset(self) -> None:
        """Import a preset JSON file chosen by the user into the repository."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Importar Preset", "", "Arquivos JSON (*.json)"
        )
        if not file_path:
            return
        try:
            imported = self._preset_repo.import_preset(Path(file_path))
        except (PresetNotFoundError, InvalidPresetError) as exc:
            QMessageBox.warning(self, "Erro ao Importar Preset", str(exc))
            return

        self._controls_panel.set_preset_list(
            self._preset_repo.list_presets(), selected=imported.name
        )
        self._apply_preset_by_name(imported.name)
        self.statusBar().showMessage(f"Preset '{imported.name}' importado.")

    def _export_current_preset(self) -> None:
        """Export the currently selected preset to a user-selected JSON path."""
        name = self._controls_panel.current_preset_name
        if not name:
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Exportar Preset", f"{name}.json", "Arquivos JSON (*.json)"
        )
        if not file_path:
            return
        try:
            self._preset_repo.export_preset(name, Path(file_path))
        except (PresetNotFoundError, InvalidPresetError) as exc:
            QMessageBox.warning(self, "Erro ao Exportar Preset", str(exc))
            return
        self.statusBar().showMessage(f"Preset '{name}' exportado.")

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

    def _on_compare_changed(self, bypass: bool) -> None:
        """Bypass both filters and virtual background while holding the compare button."""
        self._pipeline.set_bypass(bypass)
        self._background.set_bypass(bypass)

    def _on_crop_config_changed(self, config: CropConfig) -> None:
        """Update the thread-safe cropper configuration."""
        self._cropper.set_config(config)

    def _on_background_config_changed(self, config: BackgroundConfig) -> None:
        """Update the thread-safe background processor configuration."""
        try:
            self._background.set_config(config)
        except BackgroundImageError as exc:
            QMessageBox.warning(self, "Imagem de Fundo Inválida", str(exc))
            self._controls_panel.sync_background_config(self._background.config)

    def _browse_background_image(self) -> None:
        """Open a file dialog for the user to choose a virtual background image."""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher Imagem de Fundo",
            "",
            "Imagens (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if file_path:
            self._controls_panel.set_background_image_path(file_path)

    def _on_processing_warning(self, message: str) -> None:
        """Show a non-fatal warning when an AI vision model fails to initialize."""
        self.statusBar().showMessage(f"Aviso de processamento: {message}")
        QMessageBox.warning(self, "Recurso Indisponível", message)

    def _refresh_cameras(self) -> None:
        """Detect available cameras and restore the last selected camera if present."""
        self._worker.stop_capture()
        devices = self._capture.list_available_cameras()
        saved_camera = self._settings.value("last_camera_index")

        self._is_populating_controls = True
        try:
            self._camera_combo.clear()
            for device in devices:
                self._camera_combo.addItem(device.name, userData=device.index)
            if saved_camera is not None:
                idx = self._camera_combo.findData(int(saved_camera))
                if idx >= 0:
                    self._camera_combo.setCurrentIndex(idx)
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

    def _open_camera_driver_settings(self) -> None:
        """Open the native OS webcam driver settings dialog (focus, exposure, sharpness)."""
        opened = self._capture.open_driver_settings()
        if not opened:
            QMessageBox.information(
                self,
                "Configurações da Câmera",
                "O driver desta câmera não expõe painel de configurações nativo ou a câmera não está ativa.",
            )

    def _on_metrics_updated(
        self,
        fps: float,
        timings: tuple[FilterTiming, ...],
        total_ms: float,
        background_ms: float,
    ) -> None:
        """Update FPS readout, per-filter timings, background timing, and status bar."""
        self._fps_label.setText(f"FPS: {fps:.1f}" if fps > 0 else "FPS: --")
        self._controls_panel.update_timings(timings, total_ms, background_ms)
        if fps > 0 and self._capture.config is not None:
            cfg = self._capture.config
            actual_w, actual_h = self._capture.actual_size
            cap_label = (
                f"{actual_w}x{actual_h}"
                if actual_w > 0 and actual_h > 0
                else f"{cfg.width}x{cfg.height}"
            )
            out_w, out_h = self._cropper.get_output_size()
            bg_suffix = f" | Fundo: {background_ms:.1f} ms" if background_ms > 0 else ""
            self.statusBar().showMessage(
                f"Câmera {cfg.device_index} (Real: {cap_label}) → Saída {out_w}x{out_h} @ {fps:.1f} fps | Filtros: {total_ms:.1f} ms{bg_suffix}"
            )

    def _on_capture_error(self, message: str) -> None:
        """Display a friendly error message when camera capture fails."""
        self._preview.clear_preview(f"Erro na câmera:\n{message}")
        self.statusBar().showMessage(f"Erro: {message}")
