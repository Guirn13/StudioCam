"""Side panel with presets, filter controls, per-stage timings, and crop/output controls."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.background import BackgroundConfig
from core.crop import CropConfig, compute_output_size
from core.filters import Filter, FilterParameterSpec
from core.pipeline import FilterTiming

ASPECT_OPTIONS: tuple[tuple[str, str], ...] = (
    ("16:9 (Widescreen)", "16:9"),
    ("4:3 (Clássico)", "4:3"),
    ("1:1 (Quadrado)", "1:1"),
    ("9:16 (Vertical)", "9:16"),
    ("Personalizada", "custom"),
)

BACKGROUND_MODE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Desativado", "none"),
    ("Desfocar Fundo", "blur"),
    ("Imagem de Fundo", "image"),
)

OUTPUT_QUALITIES: tuple[str, ...] = ("720p", "1080p")


@dataclass
class _SliderBinding:
    spec: FilterParameterSpec
    slider: QSlider
    value_label: QLabel


class ControlsPanel(QWidget):
    """Presents preset management, filter sliders, timings, and crop/output controls."""

    filter_toggled = Signal(str, bool)
    parameter_changed = Signal(str, str, float)
    compare_pressed_changed = Signal(bool)
    crop_config_changed = Signal(object)
    background_config_changed = Signal(object)
    background_image_browse_requested = Signal()

    preset_selected = Signal(str)
    preset_save_requested = Signal()
    preset_new_requested = Signal()
    preset_rename_requested = Signal()
    preset_delete_requested = Signal()
    preset_import_requested = Signal()
    preset_export_requested = Signal()

    def __init__(
        self,
        filters: tuple[Filter, ...],
        initial_crop: CropConfig,
        initial_background: BackgroundConfig,
    ) -> None:
        super().__init__()
        self._timing_labels: dict[str, QLabel] = {}
        self._filter_toggles: dict[str, QCheckBox] = {}
        self._filter_sliders: dict[tuple[str, str], _SliderBinding] = {}
        self._is_syncing_filters = False

        self._preset_combo = QComboBox()
        self._is_populating_presets = False
        self._total_time_label = QLabel("Pipeline total: 0.0 ms")
        self._compare_button = QPushButton("Segurar: Ver Original")

        self._aspect_combo = QComboBox()
        self._custom_w_spin = QDoubleSpinBox()
        self._custom_h_spin = QDoubleSpinBox()
        self._quality_combo = QComboBox()
        self._output_size_label = QLabel("")
        self._zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self._zoom_value_label = QLabel("1.00x")
        self._offset_x_slider = QSlider(Qt.Orientation.Horizontal)
        self._offset_x_label = QLabel("0%")
        self._offset_y_slider = QSlider(Qt.Orientation.Horizontal)
        self._offset_y_label = QLabel("0%")
        self._face_track_checkbox = QCheckBox("Seguir rosto automaticamente")
        self._face_smooth_slider = QSlider(Qt.Orientation.Horizontal)
        self._face_smooth_label = QLabel("85%")
        self._face_track_hint = QLabel(
            "Posição X/Y automática. Aumente o Zoom (>1.0x) ou use 1:1 / 9:16 para seguir o rosto."
        )
        self._is_updating_crop_ui = False

        self._bg_mode_combo = QComboBox()
        self._bg_blur_group = QGroupBox("Desfoque de Fundo")
        self._bg_blur_slider = QSlider(Qt.Orientation.Horizontal)
        self._bg_blur_label = QLabel("25")
        self._bg_image_group = QGroupBox("Imagem de Fundo")
        self._bg_image_label = QLabel("Nenhuma imagem selecionada")
        self._bg_image_path = ""
        self._bg_edge_group = QGroupBox("Refinamento de Bordas")
        self._bg_edge_slider = QSlider(Qt.Orientation.Horizontal)
        self._bg_edge_label = QLabel("50%")
        self._bg_threshold_slider = QSlider(Qt.Orientation.Horizontal)
        self._bg_threshold_label = QLabel("55%")
        self._bg_timing_label = QLabel("Fundo: off")
        self._is_updating_bg_ui = False

        self.setMinimumWidth(315)
        self.setMaximumWidth(380)
        self._build_ui(filters, initial_crop, initial_background)

    @property
    def current_preset_name(self) -> str:
        """Return the currently selected preset name in the combo box."""
        return self._preset_combo.currentText().strip()

    def set_preset_list(self, names: list[str], selected: str = "") -> None:
        """Populate the preset dropdown without firing selection signals."""
        self._is_populating_presets = True
        try:
            self._preset_combo.clear()
            for name in names:
                self._preset_combo.addItem(name)
            if selected:
                idx = self._preset_combo.findText(selected)
                if idx >= 0:
                    self._preset_combo.setCurrentIndex(idx)
        finally:
            self._is_populating_presets = False

    def sync_from_state(
        self,
        filters: tuple[Filter, ...],
        crop: CropConfig,
        background: BackgroundConfig,
    ) -> None:
        """Synchronize all filter, crop, and background widgets with loaded domain state."""
        self._is_syncing_filters = True
        try:
            for flt in filters:
                toggle = self._filter_toggles.get(flt.name)
                if toggle is not None:
                    toggle.setChecked(flt.enabled)
                for spec in flt.parameter_specs():
                    binding = self._filter_sliders.get((flt.name, spec.key))
                    if binding is None:
                        continue
                    value = flt.get_parameter(spec.key)
                    tick = int(round((value - spec.min_value) / spec.step))
                    binding.slider.setValue(tick)
                    binding.value_label.setText(self._format_value(value, spec))
        finally:
            self._is_syncing_filters = False

        self._apply_crop_to_controls(crop)
        self._apply_background_to_controls(background)

    def set_background_image_path(self, image_path: str) -> None:
        """Update the selected background image path, switch to image mode, and emit change."""
        self._is_updating_bg_ui = True
        try:
            self._bg_image_path = image_path
            if image_path:
                img_idx = self._bg_mode_combo.findData("image")
                if img_idx >= 0:
                    self._bg_mode_combo.setCurrentIndex(img_idx)
            config = self._build_background_config_from_ui()
            self._update_background_ui_state(config)
        finally:
            self._is_updating_bg_ui = False

        self.background_config_changed.emit(self._build_background_config_from_ui())

    def sync_background_config(self, config: BackgroundConfig) -> None:
        """Externally synchronize background controls (e.g., after an invalid image fallback)."""
        self._apply_background_to_controls(config)

    def update_timings(
        self,
        timings: tuple[FilterTiming, ...],
        total_ms: float,
        background_ms: float = 0.0,
    ) -> None:
        """Update per-filter, background, and total processing duration labels."""
        combined_ms = total_ms + background_ms
        self._total_time_label.setText(f"Pipeline total: {combined_ms:.1f} ms")
        self._bg_timing_label.setText(
            f"Fundo: {background_ms:.1f} ms" if background_ms > 0.0 else "Fundo: off"
        )
        for timing in timings:
            label = self._timing_labels.get(timing.name)
            if label is None:
                continue
            label.setText(f"{timing.elapsed_ms:.1f} ms" if timing.enabled else "off")

    def _build_ui(
        self,
        filters: tuple[Filter, ...],
        initial_crop: CropConfig,
        initial_background: BackgroundConfig,
    ) -> None:
        """Assemble presets group, compare button, timing readout, and tabs."""
        self._compare_button.pressed.connect(
            lambda: self.compare_pressed_changed.emit(True)
        )
        self._compare_button.released.connect(
            lambda: self.compare_pressed_changed.emit(False)
        )

        tabs = QTabWidget()
        tabs.addTab(self._build_filters_tab(filters), "Filtros")
        tabs.addTab(self._build_background_tab(initial_background), "Fundo")
        tabs.addTab(self._build_crop_tab(initial_crop), "Recorte & Saída")

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(4, 0, 0, 0)
        root_layout.addWidget(self._create_presets_group())
        root_layout.addWidget(self._compare_button)
        root_layout.addWidget(self._total_time_label)
        root_layout.addWidget(tabs, stretch=1)

    def _create_presets_group(self) -> QGroupBox:
        """Create preset selector dropdown and CRUD + import/export buttons."""
        group = QGroupBox("Presets")
        layout = QVBoxLayout(group)
        layout.setSpacing(6)

        self._preset_combo.currentTextChanged.connect(self._on_preset_combo_changed)
        layout.addWidget(self._preset_combo)

        btn_save = QPushButton("Salvar")
        btn_new = QPushButton("Novo")
        btn_rename = QPushButton("Renomear")
        btn_delete = QPushButton("Excluir")
        btn_import = QPushButton("Importar")
        btn_export = QPushButton("Exportar")

        btn_save.clicked.connect(self.preset_save_requested.emit)
        btn_new.clicked.connect(self.preset_new_requested.emit)
        btn_rename.clicked.connect(self.preset_rename_requested.emit)
        btn_delete.clicked.connect(self.preset_delete_requested.emit)
        btn_import.clicked.connect(self.preset_import_requested.emit)
        btn_export.clicked.connect(self.preset_export_requested.emit)

        grid = QGridLayout()
        grid.setSpacing(4)
        grid.addWidget(btn_save, 0, 0)
        grid.addWidget(btn_new, 0, 1)
        grid.addWidget(btn_rename, 0, 2)
        grid.addWidget(btn_delete, 1, 0)
        grid.addWidget(btn_import, 1, 1)
        grid.addWidget(btn_export, 1, 2)
        layout.addLayout(grid)
        return group

    def _on_preset_combo_changed(self, name: str) -> None:
        if not self._is_populating_presets and name.strip():
            self.preset_selected.emit(name.strip())

    def _build_filters_tab(self, filters: tuple[Filter, ...]) -> QScrollArea:
        """Create the scrollable filter cards tab."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 6, 8, 6)
        layout.setSpacing(8)

        for flt in filters:
            layout.addWidget(self._create_filter_card(flt))
        layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(container)
        return scroll

    def _build_background_tab(self, initial_bg: BackgroundConfig) -> QScrollArea:
        """Create the virtual background blur and custom image replacement tab."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 6, 8, 6)
        layout.setSpacing(10)

        mode_group = QGroupBox("Modo de Fundo")
        mode_layout = QVBoxLayout(mode_group)
        mode_layout.setSpacing(6)
        for label, mode in BACKGROUND_MODE_OPTIONS:
            self._bg_mode_combo.addItem(label, userData=mode)
        mode_layout.addWidget(self._bg_mode_combo)
        self._bg_timing_label.setStyleSheet("color: #888888; font-size: 11px;")
        mode_layout.addWidget(self._bg_timing_label)
        layout.addWidget(mode_group)

        blur_layout = QVBoxLayout(self._bg_blur_group)
        self._bg_blur_slider.setRange(5, 65)
        self._bg_blur_slider.setSingleStep(2)
        blur_layout.addLayout(
            self._wrap_slider("Intensidade", self._bg_blur_label, self._bg_blur_slider)
        )
        layout.addWidget(self._bg_blur_group)

        image_layout = QVBoxLayout(self._bg_image_group)
        image_layout.setSpacing(6)
        self._bg_image_label.setWordWrap(True)
        self._bg_image_label.setStyleSheet("color: #6b7280; font-size: 11px;")
        image_layout.addWidget(self._bg_image_label)

        image_buttons = QHBoxLayout()
        btn_choose = QPushButton("Escolher Imagem...")
        btn_clear = QPushButton("Limpar")
        btn_choose.clicked.connect(self.background_image_browse_requested.emit)
        btn_clear.clicked.connect(self._clear_background_image)
        image_buttons.addWidget(btn_choose)
        image_buttons.addWidget(btn_clear)
        image_layout.addLayout(image_buttons)
        layout.addWidget(self._bg_image_group)

        edge_layout = QVBoxLayout(self._bg_edge_group)
        self._bg_edge_slider.setRange(0, 100)
        self._bg_threshold_slider.setRange(25, 85)
        edge_layout.addLayout(
            self._wrap_slider("Suavização das Bordas", self._bg_edge_label, self._bg_edge_slider)
        )
        edge_layout.addLayout(
            self._wrap_slider(
                "Recorte (Cortar Cadeira / Fundo)",
                self._bg_threshold_label,
                self._bg_threshold_slider,
            )
        )
        layout.addWidget(self._bg_edge_group)
        layout.addStretch()

        self._apply_background_to_controls(initial_bg)
        self._bg_mode_combo.currentIndexChanged.connect(self._on_background_control_changed)
        self._bg_blur_slider.valueChanged.connect(self._on_background_control_changed)
        self._bg_edge_slider.valueChanged.connect(self._on_background_control_changed)
        self._bg_threshold_slider.valueChanged.connect(self._on_background_control_changed)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(container)
        return scroll

    def _clear_background_image(self) -> None:
        """Clear the selected background image path and notify listeners."""
        self._bg_image_path = ""
        self._on_background_control_changed()

    def _apply_background_to_controls(self, config: BackgroundConfig) -> None:
        """Synchronize background widgets with a BackgroundConfig without emitting loops."""
        self._is_updating_bg_ui = True
        try:
            mode_idx = self._bg_mode_combo.findData(config.mode)
            self._bg_mode_combo.setCurrentIndex(max(0, mode_idx))
            self._bg_blur_slider.setValue(config.blur_strength)
            self._bg_edge_slider.setValue(int(round(config.edge_softness * 100)))
            self._bg_threshold_slider.setValue(int(round(config.mask_threshold * 100)))
            self._bg_image_path = config.image_path
            self._update_background_ui_state(config)
        finally:
            self._is_updating_bg_ui = False

    def _build_background_config_from_ui(self) -> BackgroundConfig:
        """Construct an immutable BackgroundConfig from current background widgets."""
        return BackgroundConfig(
            mode=str(self._bg_mode_combo.currentData()),
            blur_strength=int(self._bg_blur_slider.value()),
            image_path=self._bg_image_path,
            edge_softness=self._bg_edge_slider.value() / 100.0,
            mask_threshold=self._bg_threshold_slider.value() / 100.0,
        )

    def _on_background_control_changed(self) -> None:
        """Emit background_config_changed when any background control is modified."""
        if self._is_updating_bg_ui:
            return
        config = self._build_background_config_from_ui()
        self._update_background_ui_state(config)
        self.background_config_changed.emit(config)

    def _update_background_ui_state(self, config: BackgroundConfig) -> None:
        """Update enabled states and live readouts for background controls."""
        self._bg_blur_group.setEnabled(config.mode == "blur")
        self._bg_image_group.setEnabled(config.mode == "image")
        self._bg_edge_group.setEnabled(config.mode != "none")
        self._bg_blur_label.setText(str(config.blur_strength))
        self._bg_edge_label.setText(f"{int(round(config.edge_softness * 100))}%")
        self._bg_threshold_label.setText(f"{int(round(config.mask_threshold * 100))}%")
        if config.image_path:
            self._bg_image_label.setText(f"Arquivo: {Path(config.image_path).name}")
        else:
            self._bg_image_label.setText("Nenhuma imagem selecionada")

    def _build_crop_tab(self, initial_crop: CropConfig) -> QScrollArea:
        """Create the crop aspect ratio, zoom, pan, face tracking, and output quality tab."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 6, 8, 6)
        layout.setSpacing(10)

        layout.addWidget(self._create_aspect_group())
        layout.addWidget(self._create_framing_group())
        layout.addWidget(self._create_face_tracking_group())

        reset_button = QPushButton("Resetar Recorte")
        reset_button.clicked.connect(self._reset_crop)
        layout.addWidget(reset_button)
        layout.addStretch()

        self._apply_crop_to_controls(initial_crop)
        self._connect_crop_signals()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(container)
        return scroll

    def _create_aspect_group(self) -> QGroupBox:
        """Create aspect ratio and output resolution controls."""
        group = QGroupBox("Formato e Resolução de Saída")
        layout = QVBoxLayout(group)
        layout.setSpacing(6)

        for label, mode in ASPECT_OPTIONS:
            self._aspect_combo.addItem(label, userData=mode)
        layout.addWidget(QLabel("Proporção:"))
        layout.addWidget(self._aspect_combo)

        self._custom_w_spin.setRange(1.0, 32.0)
        self._custom_w_spin.setDecimals(1)
        self._custom_h_spin.setRange(1.0, 32.0)
        self._custom_h_spin.setDecimals(1)

        custom_row = QHBoxLayout()
        custom_row.addWidget(QLabel("Personalizada:"))
        custom_row.addWidget(self._custom_w_spin)
        custom_row.addWidget(QLabel(":"))
        custom_row.addWidget(self._custom_h_spin)
        layout.addLayout(custom_row)

        for quality in OUTPUT_QUALITIES:
            self._quality_combo.addItem(quality, userData=quality)
        layout.addWidget(QLabel("Qualidade de saída:"))
        layout.addWidget(self._quality_combo)

        self._output_size_label.setStyleSheet("color: #3b82f6; font-weight: bold;")
        layout.addWidget(self._output_size_label)
        return group

    def _create_framing_group(self) -> QGroupBox:
        """Create zoom and X/Y pan sliders."""
        group = QGroupBox("Enquadramento (Zoom e Posição)")
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        self._zoom_slider.setRange(100, 300)
        self._offset_x_slider.setRange(-100, 100)
        self._offset_y_slider.setRange(-100, 100)

        layout.addLayout(
            self._wrap_slider("Zoom", self._zoom_value_label, self._zoom_slider)
        )
        layout.addLayout(
            self._wrap_slider("Posição X", self._offset_x_label, self._offset_x_slider)
        )
        layout.addLayout(
            self._wrap_slider("Posição Y", self._offset_y_label, self._offset_y_slider)
        )
        return group

    def _create_face_tracking_group(self) -> QGroupBox:
        """Create automatic face tracking toggle and smoothing controls."""
        group = QGroupBox("Rastreamento Facial (Auto-Framing)")
        layout = QVBoxLayout(group)
        layout.setSpacing(6)

        layout.addWidget(self._face_track_checkbox)
        self._face_smooth_slider.setRange(0, 95)
        layout.addLayout(
            self._wrap_slider("Suavização", self._face_smooth_label, self._face_smooth_slider)
        )
        self._face_track_hint.setWordWrap(True)
        self._face_track_hint.setStyleSheet("color: #6b7280; font-size: 11px;")
        layout.addWidget(self._face_track_hint)
        return group

    @staticmethod
    def _wrap_slider(title: str, value_label: QLabel, slider: QSlider) -> QVBoxLayout:
        """Build a titled slider block with a right-aligned live readout."""
        block = QVBoxLayout()
        block.setSpacing(2)
        header = QHBoxLayout()
        header.addWidget(QLabel(title))
        header.addStretch()
        header.addWidget(value_label)
        block.addLayout(header)
        block.addWidget(slider)
        return block

    def _connect_crop_signals(self) -> None:
        """Wire crop controls to emit a single immutable CropConfig on change."""
        self._aspect_combo.currentIndexChanged.connect(self._on_crop_control_changed)
        self._custom_w_spin.valueChanged.connect(self._on_crop_control_changed)
        self._custom_h_spin.valueChanged.connect(self._on_crop_control_changed)
        self._quality_combo.currentIndexChanged.connect(self._on_crop_control_changed)
        self._zoom_slider.valueChanged.connect(self._on_crop_control_changed)
        self._offset_x_slider.valueChanged.connect(self._on_crop_control_changed)
        self._offset_y_slider.valueChanged.connect(self._on_crop_control_changed)
        self._face_track_checkbox.toggled.connect(self._on_face_tracking_toggled)
        self._face_smooth_slider.valueChanged.connect(self._on_crop_control_changed)

    def _on_face_tracking_toggled(self, enabled: bool) -> None:
        """Bump zoom slightly when enabling tracking on unzoomed 16:9 so pan has headroom."""
        if not self._is_updating_crop_ui and enabled:
            aspect_mode = str(self._aspect_combo.currentData())
            if aspect_mode == "16:9" and self._zoom_slider.value() < 130:
                self._is_updating_crop_ui = True
                try:
                    self._zoom_slider.setValue(140)
                finally:
                    self._is_updating_crop_ui = False
        self._on_crop_control_changed()

    def _apply_crop_to_controls(self, config: CropConfig) -> None:
        """Synchronize UI widgets with a CropConfig without emitting change loops."""
        self._is_updating_crop_ui = True
        try:
            aspect_idx = self._aspect_combo.findData(config.aspect_mode)
            self._aspect_combo.setCurrentIndex(max(0, aspect_idx))
            self._custom_w_spin.setValue(config.custom_width_ratio)
            self._custom_h_spin.setValue(config.custom_height_ratio)

            quality_idx = self._quality_combo.findData(config.output_quality)
            self._quality_combo.setCurrentIndex(max(0, quality_idx))

            self._zoom_slider.setValue(int(round(config.zoom * 100)))
            self._offset_x_slider.setValue(int(round(config.offset_x * 100)))
            self._offset_y_slider.setValue(int(round(config.offset_y * 100)))
            self._face_track_checkbox.setChecked(config.face_tracking_enabled)
            self._face_smooth_slider.setValue(int(round(config.face_tracking_smoothing * 100)))
            self._update_crop_labels(config)
        finally:
            self._is_updating_crop_ui = False

    def _on_crop_control_changed(self) -> None:
        """Build a fresh CropConfig from current controls and emit crop_config_changed."""
        if self._is_updating_crop_ui:
            return

        config = CropConfig(
            aspect_mode=str(self._aspect_combo.currentData()),
            custom_width_ratio=float(self._custom_w_spin.value()),
            custom_height_ratio=float(self._custom_h_spin.value()),
            zoom=self._zoom_slider.value() / 100.0,
            offset_x=self._offset_x_slider.value() / 100.0,
            offset_y=self._offset_y_slider.value() / 100.0,
            output_quality=str(self._quality_combo.currentData()),
            face_tracking_enabled=self._face_track_checkbox.isChecked(),
            face_tracking_smoothing=self._face_smooth_slider.value() / 100.0,
        )
        self._update_crop_labels(config)
        self.crop_config_changed.emit(config)

    def _update_crop_labels(self, config: CropConfig) -> None:
        """Update output dimension badge, custom ratio state, and framing readouts."""
        is_custom = config.aspect_mode == "custom"
        self._custom_w_spin.setEnabled(is_custom)
        self._custom_h_spin.setEnabled(is_custom)

        self._offset_x_slider.setEnabled(not config.face_tracking_enabled)
        self._offset_y_slider.setEnabled(not config.face_tracking_enabled)
        self._face_smooth_slider.setEnabled(config.face_tracking_enabled)

        out_w, out_h = compute_output_size(config)
        self._output_size_label.setText(f"Resolução final: {out_w} × {out_h} px")
        self._zoom_value_label.setText(f"{config.zoom:.2f}x")
        self._offset_x_label.setText(f"{int(round(config.offset_x * 100))}%")
        self._offset_y_label.setText(f"{int(round(config.offset_y * 100))}%")
        self._face_smooth_label.setText(
            f"{int(round(config.face_tracking_smoothing * 100))}%"
        )

    def _reset_crop(self) -> None:
        """Restore default 16:9 720p centered framing."""
        default_config = CropConfig()
        self._apply_crop_to_controls(default_config)
        self.crop_config_changed.emit(default_config)

    def _create_filter_card(self, flt: Filter) -> QGroupBox:
        """Create a titled card with enable toggle, timing badge, and parameter sliders."""
        card = QGroupBox()
        card_layout = QVBoxLayout(card)
        card_layout.setSpacing(6)

        header_layout = QHBoxLayout()
        toggle = QCheckBox(flt.display_name)
        toggle.setChecked(flt.enabled)
        toggle.toggled.connect(
            lambda checked, name=flt.name: self._on_filter_toggled(name, checked)
        )
        self._filter_toggles[flt.name] = toggle

        timing_label = QLabel("off")
        timing_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        timing_label.setStyleSheet("color: #888888; font-size: 11px;")
        self._timing_labels[flt.name] = timing_label

        header_layout.addWidget(toggle)
        header_layout.addStretch()
        header_layout.addWidget(timing_label)
        card_layout.addLayout(header_layout)

        for spec in flt.parameter_specs():
            card_layout.addLayout(
                self._create_slider_row(flt.name, spec, flt.get_parameter(spec.key))
            )

        return card

    def _create_slider_row(
        self,
        filter_name: str,
        spec: FilterParameterSpec,
        initial_value: float,
    ) -> QVBoxLayout:
        """Build a labeled slider mapped cleanly between integer ticks and float steps."""
        row_layout = QVBoxLayout()
        row_layout.setSpacing(2)

        top_row = QHBoxLayout()
        name_label = QLabel(spec.label)
        value_label = QLabel(self._format_value(initial_value, spec))
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        top_row.addWidget(name_label)
        top_row.addStretch()
        top_row.addWidget(value_label)

        steps_count = int(round((spec.max_value - spec.min_value) / spec.step))
        initial_tick = int(round((initial_value - spec.min_value) / spec.step))

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setMinimum(0)
        slider.setMaximum(steps_count)
        slider.setValue(initial_tick)
        slider.valueChanged.connect(
            lambda tick, fn=filter_name, sp=spec, lbl=value_label: self._on_slider_moved(
                fn, sp, tick, lbl
            )
        )
        self._filter_sliders[(filter_name, spec.key)] = _SliderBinding(
            spec=spec,
            slider=slider,
            value_label=value_label,
        )

        row_layout.addLayout(top_row)
        row_layout.addWidget(slider)
        return row_layout

    def _on_filter_toggled(self, filter_name: str, enabled: bool) -> None:
        if not self._is_syncing_filters:
            self.filter_toggled.emit(filter_name, enabled)

    def _on_slider_moved(
        self,
        filter_name: str,
        spec: FilterParameterSpec,
        tick: int,
        value_label: QLabel,
    ) -> None:
        """Convert integer slider tick back to domain float and emit parameter_changed."""
        value = spec.min_value + (tick * spec.step)
        value_label.setText(self._format_value(value, spec))
        if not self._is_syncing_filters:
            self.parameter_changed.emit(filter_name, spec.key, value)

    @staticmethod
    def _format_value(value: float, spec: FilterParameterSpec) -> str:
        """Format a slider readout according to its step precision and unit."""
        if spec.step >= 1.0:
            return f"{int(round(value))}{spec.unit}"
        return f"{value:.2f}{spec.unit}"
