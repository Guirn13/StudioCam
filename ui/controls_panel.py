"""Side panel with per-filter toggles, sliders, timings, and original-view button."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core.filters import Filter, FilterParameterSpec
from core.pipeline import FilterTiming


class ControlsPanel(QWidget):
    """Presents filter controls and real-time per-stage execution timings."""

    filter_toggled = Signal(str, bool)
    parameter_changed = Signal(str, str, float)
    compare_pressed_changed = Signal(bool)

    def __init__(self, filters: tuple[Filter, ...]) -> None:
        super().__init__()
        self._timing_labels: dict[str, QLabel] = {}
        self._total_time_label = QLabel("Pipeline total: 0.0 ms")
        self._compare_button = QPushButton("Segurar: Ver Original")

        self.setMinimumWidth(300)
        self.setMaximumWidth(360)
        self._build_ui(filters)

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

    def _build_ui(self, filters: tuple[Filter, ...]) -> None:
        """Build the compare button, total timing readout, and scrollable filter list."""
        self._compare_button.pressed.connect(
            lambda: self.compare_pressed_changed.emit(True)
        )
        self._compare_button.released.connect(
            lambda: self.compare_pressed_changed.emit(False)
        )

        filters_container = QWidget()
        filters_layout = QVBoxLayout(filters_container)
        filters_layout.setContentsMargins(0, 0, 8, 0)
        filters_layout.setSpacing(8)

        for flt in filters:
            filters_layout.addWidget(self._create_filter_card(flt))
        filters_layout.addStretch()

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(filters_container)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(4, 0, 0, 0)
        root_layout.addWidget(self._compare_button)
        root_layout.addWidget(self._total_time_label)
        root_layout.addWidget(scroll_area, stretch=1)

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
