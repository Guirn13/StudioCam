"""Side panel with filter controls, per-stage timings, and crop/output framing controls."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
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

OUTPUT_QUALITIES: tuple[str, ...] = ("720p", "1080p")


class ControlsPanel(QWidget):
    """Presents filter sliders, timings, and crop/output resolution controls."""

    filter_toggled = Signal(str, bool)
    parameter_changed = Signal(str, str, float)
    compare_pressed_changed = Signal(bool)
    crop_config_changed = Signal(object)

    def __init__(
        self,
        filters: tuple[Filter, ...],
        initial_crop: CropConfig,
    ) -> None:
        super().__init__()
        self._timing_labels: dict[str, QLabel] = {}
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
        self._is_updating_crop_ui = False

        self.setMinimumWidth(310)
        self.setMaximumWidth(370)
        self._build_ui(filters, initial_crop)

    def update_timings(
        self,
        timings: tuple[FilterTiming, ...],
        total_ms: float,
    ) -> None:
        """Update per-filter and total processing duration labels."""
        self._total_time_label.setText(f"Pipeline total: {total_ms:.1f} ms")
        for timing in timings:
            label = self._timing_labels.get(timing.name)
            if label is None:
                continue
            label.setText(f"{timing.elapsed_ms:.1f} ms" if timing.enabled else "off")

    def _build_ui(
        self,
        filters: tuple[Filter, ...],
        initial_crop: CropConfig,
    ) -> None:
        """Assemble compare button, timing summary, and Filters / Crop tabs."""
        self._compare_button.pressed.connect(
            lambda: self.compare_pressed_changed.emit(True)
        )
        self._compare_button.released.connect(
            lambda: self.compare_pressed_changed.emit(False)
        )

        tabs = QTabWidget()
        tabs.addTab(self._build_filters_tab(filters), "Filtros")
        tabs.addTab(self._build_crop_tab(initial_crop), "Recorte & Saída")

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(4, 0, 0, 0)
        root_layout.addWidget(self._compare_button)
        root_layout.addWidget(self._total_time_label)
        root_layout.addWidget(tabs, stretch=1)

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

    def _build_crop_tab(self, initial_crop: CropConfig) -> QScrollArea:
        """Create the crop aspect ratio, zoom, pan, and output quality tab."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 6, 8, 6)
        layout.setSpacing(10)

        layout.addWidget(self._create_aspect_group())
        layout.addWidget(self._create_framing_group())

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
        )
        self._update_crop_labels(config)
        self.crop_config_changed.emit(config)

    def _update_crop_labels(self, config: CropConfig) -> None:
        """Update output dimension badge, custom ratio state, and framing readouts."""
        is_custom = config.aspect_mode == "custom"
        self._custom_w_spin.setEnabled(is_custom)
        self._custom_h_spin.setEnabled(is_custom)

        out_w, out_h = compute_output_size(config)
        self._output_size_label.setText(f"Resolução final: {out_w} × {out_h} px")
        self._zoom_value_label.setText(f"{config.zoom:.2f}x")
        self._offset_x_label.setText(f"{int(round(config.offset_x * 100))}%")
        self._offset_y_label.setText(f"{int(round(config.offset_y * 100))}%")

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
            lambda checked, name=flt.name: self.filter_toggled.emit(name, checked)
        )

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

        row_layout.addLayout(top_row)
        row_layout.addWidget(slider)
        return row_layout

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
        self.parameter_changed.emit(filter_name, spec.key, value)

    @staticmethod
    def _format_value(value: float, spec: FilterParameterSpec) -> str:
        """Format a slider readout according to its step precision and unit."""
        if spec.step >= 1.0:
            return f"{int(round(value))}{spec.unit}"
        return f"{value:.2f}{spec.unit}"
