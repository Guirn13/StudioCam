from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.background import BackgroundConfig
from core.crop import (
    MAX_CUSTOM_HEIGHT,
    MAX_CUSTOM_WIDTH,
    MIN_CUSTOM_SIZE,
    CropConfig,
    compute_output_size,
    ensure_tracking_headroom,
)
from core.filters import Filter, FilterParameterSpec
from core.pipeline import FilterTiming
from ui.fluid_widgets import (
    FluidSegmentedControl,
    FluidSlider,
    FluidToggleSwitch,
    create_studio_card,
)
from ui.theme import COLOR_ACCENT

ASPECT_OPTIONS: tuple[tuple[str, str], ...] = (
    ("16:9 (Widescreen)", "16:9"),
    ("4:3 (Clássico)", "4:3"),
    ("1:1 (Quadrado)", "1:1"),
    ("9:16 (Vertical)", "9:16"),
    ("Personalizada", "custom"),
)

BACKGROUND_MODE_KEYS: tuple[str, ...] = ("none", "blur", "image")
BACKGROUND_MODE_LABELS: tuple[str, ...] = ("Off", "Desfoque", "Imagem")
OUTPUT_QUALITIES: tuple[str, ...] = ("720p", "1080p")


@dataclass
class _SliderBinding:
    spec: FilterParameterSpec
    slider: FluidSlider
    value_label: QLabel


class ControlsPanel(QWidget):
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
        self.setObjectName("SidebarContainer")
        self._timing_labels: dict[str, QLabel] = {}
        self._filter_toggles: dict[str, FluidToggleSwitch] = {}
        self._filter_sliders: dict[tuple[str, str], _SliderBinding] = {}
        self._is_syncing_filters = False
        self._is_populating_presets = False
        self._is_updating_crop_ui = False
        self._is_updating_bg_ui = False

        self._init_preset_widgets()
        self._init_crop_widgets()
        self._init_background_widgets()

        self.setMinimumWidth(365)
        self.setMaximumWidth(400)
        self._build_ui(filters, initial_crop, initial_background)

    def _init_preset_widgets(self) -> None:
        self._preset_combo = QComboBox()
        self._total_time_label = QLabel("0.0 ms")
        self._total_time_label.setObjectName("TimingPill")
        self._compare_button = QPushButton("Segurar: Ver Original")
        self._compare_button.setObjectName("CompareButton")
        self._compare_button.setCursor(Qt.CursorShape.PointingHandCursor)

    def _init_crop_widgets(self) -> None:
        self._aspect_combo = QComboBox()
        self._custom_w_spin = QSpinBox()
        self._custom_h_spin = QSpinBox()
        self._quality_combo = QComboBox()
        self._output_size_label = QLabel("")
        self._output_size_label.setObjectName("AccentBadge")
        self._zoom_slider = FluidSlider(Qt.Orientation.Horizontal)
        self._zoom_value_label = QLabel("1.00x")
        self._offset_x_slider = FluidSlider(Qt.Orientation.Horizontal)
        self._offset_x_label = QLabel("0%")
        self._offset_y_slider = FluidSlider(Qt.Orientation.Horizontal)
        self._offset_y_label = QLabel("0%")
        self._face_track_switch = FluidToggleSwitch(checked=False, active_color=COLOR_ACCENT)
        self._face_smooth_slider = FluidSlider(Qt.Orientation.Horizontal)
        self._face_smooth_label = QLabel("85%")
        self._face_track_hint = QLabel(
            "Ajusta X/Y automaticamente. Use Zoom > 1.0x ou 1:1 / 9:16 para seguir o rosto."
        )
        self._face_track_hint.setObjectName("MutedCaption")

    def _init_background_widgets(self) -> None:
        self._bg_mode_segment = FluidSegmentedControl(BACKGROUND_MODE_LABELS)
        self._bg_blur_card = create_studio_card()
        self._bg_blur_slider = FluidSlider(Qt.Orientation.Horizontal)
        self._bg_blur_label = QLabel("25")
        self._bg_image_card = create_studio_card()
        self._bg_image_label = QLabel("Nenhuma imagem selecionada")
        self._bg_image_label.setObjectName("MutedCaption")
        self._bg_image_path = ""
        self._bg_edge_card = create_studio_card()
        self._bg_edge_slider = FluidSlider(Qt.Orientation.Horizontal)
        self._bg_edge_label = QLabel("50%")
        self._bg_threshold_slider = FluidSlider(Qt.Orientation.Horizontal)
        self._bg_threshold_label = QLabel("55%")
        self._bg_timing_label = QLabel("off")
        self._bg_timing_label.setObjectName("TimingPill")

    @property
    def current_preset_name(self) -> str:
        return self._preset_combo.currentText().strip()

    def set_preset_list(self, names: list[str], selected: str = "") -> None:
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
        self._is_syncing_filters = True
        try:
            for flt in filters:
                toggle = self._filter_toggles.get(flt.name)
                if toggle is not None:
                    toggle.blockSignals(True)
                    toggle.setChecked(flt.enabled)
                    toggle.blockSignals(False)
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
        self._is_updating_bg_ui = True
        try:
            self._bg_image_path = image_path
            if image_path:
                self._bg_mode_segment.set_current_index(2, animate=True)
            config = self._build_background_config_from_ui()
            self._update_background_ui_state(config)
        finally:
            self._is_updating_bg_ui = False

        self.background_config_changed.emit(self._build_background_config_from_ui())

    def sync_background_config(self, config: BackgroundConfig) -> None:
        self._apply_background_to_controls(config)

    def update_timings(
        self,
        timings: tuple[FilterTiming, ...],
        total_ms: float,
        background_ms: float = 0.0,
    ) -> None:
        combined_ms = total_ms + background_ms
        self._total_time_label.setText(f"{combined_ms:.1f} ms")
        self._bg_timing_label.setText(
            f"{background_ms:.1f} ms" if background_ms > 0.0 else "off"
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
        self._compare_button.pressed.connect(
            lambda: self.compare_pressed_changed.emit(True)
        )
        self._compare_button.released.connect(
            lambda: self.compare_pressed_changed.emit(False)
        )

        compare_row = QHBoxLayout()
        compare_row.setSpacing(8)
        compare_row.addWidget(self._compare_button, stretch=1)
        compare_row.addWidget(self._total_time_label)

        nav = FluidSegmentedControl(("Filtros", "Fundo", "Recorte"))
        stack = QStackedWidget()
        stack.addWidget(self._build_filters_tab(filters))
        stack.addWidget(self._build_background_tab(initial_background))
        stack.addWidget(self._build_crop_tab(initial_crop))
        nav.current_index_changed.connect(stack.setCurrentIndex)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(14, 14, 14, 12)
        root_layout.setSpacing(12)
        root_layout.addWidget(self._create_presets_card())
        root_layout.addLayout(compare_row)
        root_layout.addWidget(nav)
        root_layout.addWidget(stack, stretch=1)

    def _create_presets_card(self) -> QFrame:
        card = create_studio_card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(8)

        title = QLabel("Presets")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(6)
        self._preset_combo.currentTextChanged.connect(self._on_preset_combo_changed)
        row.addWidget(self._preset_combo, stretch=1)

        btn_save = QPushButton("Salvar")
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.clicked.connect(self.preset_save_requested.emit)
        row.addWidget(btn_save)

        btn_more = QPushButton("⋯")
        btn_more.setObjectName("OverflowButton")
        btn_more.setFixedWidth(34)
        btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_more.setToolTip("Gerenciar presets")
        btn_more.setMenu(self._build_presets_menu())
        row.addWidget(btn_more)

        layout.addLayout(row)
        return card

    def _build_presets_menu(self) -> QMenu:
        menu = QMenu(self)

        act_new = QAction("Novo preset...", self)
        act_new.triggered.connect(self.preset_new_requested.emit)
        menu.addAction(act_new)

        act_rename = QAction("Renomear...", self)
        act_rename.triggered.connect(self.preset_rename_requested.emit)
        menu.addAction(act_rename)

        menu.addSeparator()

        act_import = QAction("Importar JSON...", self)
        act_import.triggered.connect(self.preset_import_requested.emit)
        menu.addAction(act_import)

        act_export = QAction("Exportar JSON...", self)
        act_export.triggered.connect(self.preset_export_requested.emit)
        menu.addAction(act_export)

        menu.addSeparator()

        act_delete = QAction("Excluir preset", self)
        act_delete.triggered.connect(self.preset_delete_requested.emit)
        menu.addAction(act_delete)

        return menu

    def _on_preset_combo_changed(self, name: str) -> None:
        if not self._is_populating_presets and name.strip():
            self.preset_selected.emit(name.strip())

    def _build_filters_tab(self, filters: tuple[Filter, ...]) -> QScrollArea:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 2, 4, 8)
        layout.setSpacing(10)

        for flt in filters:
            layout.addWidget(self._create_filter_card(flt))
        layout.addStretch()
        return self._wrap_scroll(container)

    def _build_background_tab(self, initial_bg: BackgroundConfig) -> QScrollArea:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 2, 4, 8)
        layout.setSpacing(10)

        layout.addWidget(self._create_bg_mode_card())
        layout.addWidget(self._setup_bg_blur_card())
        layout.addWidget(self._setup_bg_image_card())
        layout.addWidget(self._setup_bg_edge_card())
        layout.addStretch()

        self._apply_background_to_controls(initial_bg)
        self._bg_mode_segment.current_index_changed.connect(
            self._on_background_control_changed
        )
        self._bg_blur_slider.valueChanged.connect(self._on_background_control_changed)
        self._bg_edge_slider.valueChanged.connect(self._on_background_control_changed)
        self._bg_threshold_slider.valueChanged.connect(self._on_background_control_changed)
        return self._wrap_scroll(container)

    def _create_bg_mode_card(self) -> QFrame:
        mode_card = create_studio_card()
        mode_layout = QVBoxLayout(mode_card)
        mode_layout.setContentsMargins(12, 11, 12, 12)
        mode_layout.setSpacing(9)

        mode_header = QHBoxLayout()
        mode_title = QLabel("Modo de Fundo")
        mode_title.setObjectName("SectionTitle")
        mode_header.addWidget(mode_title)
        mode_header.addStretch()
        mode_header.addWidget(self._bg_timing_label)
        mode_layout.addLayout(mode_header)
        mode_layout.addWidget(self._bg_mode_segment)
        return mode_card

    def _setup_bg_blur_card(self) -> QFrame:
        blur_layout = QVBoxLayout(self._bg_blur_card)
        blur_layout.setContentsMargins(12, 11, 12, 12)
        blur_layout.setSpacing(8)
        blur_title = QLabel("Desfoque de Fundo")
        blur_title.setObjectName("SectionTitle")
        blur_layout.addWidget(blur_title)
        self._bg_blur_slider.setRange(5, 65)
        self._bg_blur_slider.setSingleStep(2)
        blur_layout.addLayout(
            self._wrap_slider("Intensidade", self._bg_blur_label, self._bg_blur_slider)
        )
        return self._bg_blur_card

    def _setup_bg_image_card(self) -> QFrame:
        image_layout = QVBoxLayout(self._bg_image_card)
        image_layout.setContentsMargins(12, 11, 12, 12)
        image_layout.setSpacing(8)
        image_title = QLabel("Imagem Personalizada")
        image_title.setObjectName("SectionTitle")
        image_layout.addWidget(image_title)
        self._bg_image_label.setWordWrap(True)
        image_layout.addWidget(self._bg_image_label)

        image_buttons = QHBoxLayout()
        image_buttons.setSpacing(8)
        btn_choose = QPushButton("Escolher Imagem...")
        btn_choose.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear = QPushButton("Limpar")
        btn_clear.setProperty("variant", "ghost")
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_choose.clicked.connect(self.background_image_browse_requested.emit)
        btn_clear.clicked.connect(self._clear_background_image)
        image_buttons.addWidget(btn_choose, stretch=1)
        image_buttons.addWidget(btn_clear)
        image_layout.addLayout(image_buttons)
        return self._bg_image_card

    def _setup_bg_edge_card(self) -> QFrame:
        edge_layout = QVBoxLayout(self._bg_edge_card)
        edge_layout.setContentsMargins(12, 11, 12, 12)
        edge_layout.setSpacing(9)
        edge_title = QLabel("Refinamento de Bordas")
        edge_title.setObjectName("SectionTitle")
        edge_layout.addWidget(edge_title)
        self._bg_edge_slider.setRange(0, 100)
        self._bg_threshold_slider.setRange(25, 85)
        edge_layout.addLayout(
            self._wrap_slider("Suavização", self._bg_edge_label, self._bg_edge_slider)
        )
        edge_layout.addLayout(
            self._wrap_slider(
                "Recorte (Fundo / Cadeira)",
                self._bg_threshold_label,
                self._bg_threshold_slider,
            )
        )
        return self._bg_edge_card

    def _clear_background_image(self) -> None:
        self._bg_image_path = ""
        self._on_background_control_changed()

    def _apply_background_to_controls(self, config: BackgroundConfig) -> None:
        self._is_updating_bg_ui = True
        try:
            mode_idx = (
                BACKGROUND_MODE_KEYS.index(config.mode)
                if config.mode in BACKGROUND_MODE_KEYS
                else 0
            )
            self._bg_mode_segment.set_current_index(mode_idx, animate=False)
            self._bg_blur_slider.setValue(config.blur_strength)
            self._bg_edge_slider.setValue(int(round(config.edge_softness * 100)))
            self._bg_threshold_slider.setValue(int(round(config.mask_threshold * 100)))
            self._bg_image_path = config.image_path
            self._update_background_ui_state(config)
        finally:
            self._is_updating_bg_ui = False

    def _build_background_config_from_ui(self) -> BackgroundConfig:
        mode_idx = self._bg_mode_segment.current_index
        mode = (
            BACKGROUND_MODE_KEYS[mode_idx]
            if 0 <= mode_idx < len(BACKGROUND_MODE_KEYS)
            else "none"
        )
        return BackgroundConfig(
            mode=mode,
            blur_strength=int(self._bg_blur_slider.value()),
            image_path=self._bg_image_path,
            edge_softness=self._bg_edge_slider.value() / 100.0,
            mask_threshold=self._bg_threshold_slider.value() / 100.0,
        )

    def _on_background_control_changed(self) -> None:
        if self._is_updating_bg_ui:
            return
        config = self._build_background_config_from_ui()
        self._update_background_ui_state(config)
        self.background_config_changed.emit(config)

    def _update_background_ui_state(self, config: BackgroundConfig) -> None:
        self._bg_blur_card.setEnabled(config.mode == "blur")
        self._bg_image_card.setEnabled(config.mode == "image")
        self._bg_edge_card.setEnabled(config.mode != "none")
        self._bg_blur_label.setText(str(config.blur_strength))
        self._bg_edge_label.setText(f"{int(round(config.edge_softness * 100))}%")
        self._bg_threshold_label.setText(f"{int(round(config.mask_threshold * 100))}%")
        if config.image_path:
            self._bg_image_label.setText(f"Arquivo: {Path(config.image_path).name}")
        else:
            self._bg_image_label.setText("Nenhuma imagem selecionada")

    def _build_crop_tab(self, initial_crop: CropConfig) -> QScrollArea:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 2, 4, 8)
        layout.setSpacing(10)

        layout.addWidget(self._create_aspect_card())
        layout.addWidget(self._create_framing_card())
        layout.addWidget(self._create_face_tracking_card())

        reset_button = QPushButton("Resetar Recorte")
        reset_button.setProperty("variant", "ghost")
        reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_button.clicked.connect(self._reset_crop)
        layout.addWidget(reset_button)
        layout.addStretch()

        self._apply_crop_to_controls(initial_crop)
        self._connect_crop_signals()
        return self._wrap_scroll(container)

    @staticmethod
    def _wrap_scroll(container: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(container)
        return scroll

    def _create_aspect_card(self) -> QFrame:
        card = create_studio_card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 11, 12, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Formato e Saída")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self._output_size_label)
        layout.addLayout(header)

        for label, mode in ASPECT_OPTIONS:
            self._aspect_combo.addItem(label, userData=mode)
        layout.addWidget(self._aspect_combo)

        self._custom_w_spin.setRange(MIN_CUSTOM_SIZE, MAX_CUSTOM_WIDTH)
        self._custom_w_spin.setSingleStep(10)
        self._custom_w_spin.setSuffix(" px")
        self._custom_h_spin.setRange(MIN_CUSTOM_SIZE, MAX_CUSTOM_HEIGHT)
        self._custom_h_spin.setSingleStep(10)
        self._custom_h_spin.setSuffix(" px")

        width_row = QHBoxLayout()
        width_caption = QLabel("Largura:")
        width_caption.setObjectName("MutedCaption")
        width_row.addWidget(width_caption)
        width_row.addWidget(self._custom_w_spin, stretch=1)
        layout.addLayout(width_row)

        height_row = QHBoxLayout()
        height_caption = QLabel("Altura:")
        height_caption.setObjectName("MutedCaption")
        height_row.addWidget(height_caption)
        height_row.addWidget(self._custom_h_spin, stretch=1)
        layout.addLayout(height_row)

        quality_row = QHBoxLayout()
        quality_caption = QLabel("Qualidade:")
        quality_caption.setObjectName("MutedCaption")
        for quality in OUTPUT_QUALITIES:
            self._quality_combo.addItem(quality, userData=quality)
        quality_row.addWidget(quality_caption)
        quality_row.addWidget(self._quality_combo, stretch=1)
        layout.addLayout(quality_row)
        return card

    def _create_framing_card(self) -> QFrame:
        card = create_studio_card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 11, 12, 12)
        layout.setSpacing(9)

        title = QLabel("Enquadramento")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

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
        return card

    def _create_face_tracking_card(self) -> QFrame:
        card = create_studio_card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 11, 12, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Seguir Rosto (Auto-Framing)")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self._face_track_switch)
        layout.addLayout(header)

        self._face_smooth_slider.setRange(0, 95)
        layout.addLayout(
            self._wrap_slider("Suavização", self._face_smooth_label, self._face_smooth_slider)
        )
        self._face_track_hint.setWordWrap(True)
        layout.addWidget(self._face_track_hint)
        return card

    @staticmethod
    def _wrap_slider(title: str, value_label: QLabel, slider: FluidSlider) -> QVBoxLayout:
        value_label.setObjectName("MetricValue")
        block = QVBoxLayout()
        block.setSpacing(2)
        header = QHBoxLayout()
        caption = QLabel(title)
        caption.setObjectName("MutedCaption")
        header.addWidget(caption)
        header.addStretch()
        header.addWidget(value_label)
        block.addLayout(header)
        block.addWidget(slider)
        return block

    def _connect_crop_signals(self) -> None:
        self._aspect_combo.currentIndexChanged.connect(self._on_crop_control_changed)
        self._custom_w_spin.valueChanged.connect(self._on_crop_control_changed)
        self._custom_h_spin.valueChanged.connect(self._on_crop_control_changed)
        self._quality_combo.currentIndexChanged.connect(self._on_crop_control_changed)
        self._zoom_slider.valueChanged.connect(self._on_crop_control_changed)
        self._offset_x_slider.valueChanged.connect(self._on_crop_control_changed)
        self._offset_y_slider.valueChanged.connect(self._on_crop_control_changed)
        self._face_track_switch.toggled.connect(self._on_face_tracking_toggled)
        self._face_smooth_slider.valueChanged.connect(self._on_crop_control_changed)

    def _on_face_tracking_toggled(self, enabled: bool) -> None:
        if self._is_updating_crop_ui:
            return
        config = ensure_tracking_headroom(self._build_crop_config_from_ui())
        if config.zoom != self._zoom_slider.value() / 100.0:
            self._apply_crop_to_controls(config)
        else:
            self._update_crop_labels(config)
        self.crop_config_changed.emit(config)

    def _apply_crop_to_controls(self, config: CropConfig) -> None:
        self._is_updating_crop_ui = True
        try:
            aspect_idx = self._aspect_combo.findData(config.aspect_mode)
            self._aspect_combo.setCurrentIndex(max(0, aspect_idx))
            self._custom_w_spin.setValue(config.custom_width)
            self._custom_h_spin.setValue(config.custom_height)

            quality_idx = self._quality_combo.findData(config.output_quality)
            self._quality_combo.setCurrentIndex(max(0, quality_idx))

            self._zoom_slider.setValue(int(round(config.zoom * 100)))
            self._offset_x_slider.setValue(int(round(config.offset_x * 100)))
            self._offset_y_slider.setValue(int(round(config.offset_y * 100)))
            self._face_track_switch.blockSignals(True)
            self._face_track_switch.setChecked(config.face_tracking_enabled)
            self._face_track_switch.blockSignals(False)
            self._face_smooth_slider.setValue(int(round(config.face_tracking_smoothing * 100)))
            self._update_crop_labels(config)
        finally:
            self._is_updating_crop_ui = False

    def _build_crop_config_from_ui(self) -> CropConfig:
        return CropConfig(
            aspect_mode=str(self._aspect_combo.currentData()),
            custom_width=int(self._custom_w_spin.value()),
            custom_height=int(self._custom_h_spin.value()),
            zoom=self._zoom_slider.value() / 100.0,
            offset_x=self._offset_x_slider.value() / 100.0,
            offset_y=self._offset_y_slider.value() / 100.0,
            output_quality=str(self._quality_combo.currentData()),
            face_tracking_enabled=self._face_track_switch.isChecked(),
            face_tracking_smoothing=self._face_smooth_slider.value() / 100.0,
        )

    def _on_crop_control_changed(self) -> None:
        if self._is_updating_crop_ui:
            return
        config = self._build_crop_config_from_ui()
        self._update_crop_labels(config)
        self.crop_config_changed.emit(config)

    def _update_crop_labels(self, config: CropConfig) -> None:
        is_custom = config.aspect_mode == "custom"
        self._custom_w_spin.setEnabled(is_custom)
        self._custom_h_spin.setEnabled(is_custom)
        self._quality_combo.setEnabled(not is_custom)

        self._offset_x_slider.setEnabled(not config.face_tracking_enabled)
        self._offset_y_slider.setEnabled(not config.face_tracking_enabled)
        self._face_smooth_slider.setEnabled(config.face_tracking_enabled)

        out_w, out_h = compute_output_size(config)
        self._output_size_label.setText(f"{out_w} × {out_h}")
        self._zoom_value_label.setText(f"{config.zoom:.2f}x")
        self._offset_x_label.setText(f"{int(round(config.offset_x * 100))}%")
        self._offset_y_label.setText(f"{int(round(config.offset_y * 100))}%")
        self._face_smooth_label.setText(
            f"{int(round(config.face_tracking_smoothing * 100))}%"
        )

    def _reset_crop(self) -> None:
        default_config = CropConfig()
        self._apply_crop_to_controls(default_config)
        self.crop_config_changed.emit(default_config)

    def _create_filter_card(self, flt: Filter) -> QFrame:
        card = create_studio_card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 11, 12, 12)
        card_layout.setSpacing(8)

        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)

        title = QLabel(flt.display_name)
        title.setObjectName("SectionTitle")

        timing_label = QLabel("off")
        timing_label.setObjectName("TimingPill")
        timing_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._timing_labels[flt.name] = timing_label

        toggle = FluidToggleSwitch(checked=flt.enabled)
        toggle.toggled.connect(
            lambda checked, name=flt.name: self._on_filter_toggled(name, checked)
        )
        self._filter_toggles[flt.name] = toggle

        header_layout.addWidget(title)
        header_layout.addStretch()
        header_layout.addWidget(timing_label)
        header_layout.addWidget(toggle)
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
        row_layout = QVBoxLayout()
        row_layout.setSpacing(2)

        top_row = QHBoxLayout()
        name_label = QLabel(spec.label)
        name_label.setObjectName("MutedCaption")
        value_label = QLabel(self._format_value(initial_value, spec))
        value_label.setObjectName("MetricValue")
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        top_row.addWidget(name_label)
        top_row.addStretch()
        top_row.addWidget(value_label)

        steps_count = int(round((spec.max_value - spec.min_value) / spec.step))
        initial_tick = int(round((initial_value - spec.min_value) / spec.step))

        slider = FluidSlider(Qt.Orientation.Horizontal)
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
        value = spec.min_value + (tick * spec.step)
        value_label.setText(self._format_value(value, spec))
        if not self._is_syncing_filters:
            self.parameter_changed.emit(filter_name, spec.key, value)

    @staticmethod
    def _format_value(value: float, spec: FilterParameterSpec) -> str:
        if spec.step >= 1.0:
            return f"{int(round(value))}{spec.unit}"
        return f"{value:.2f}{spec.unit}"
