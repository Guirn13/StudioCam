from __future__ import annotations

import math

from PySide6.QtCore import QElapsedTimer, QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QEnterEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QSlider,
    QWidget,
)

from ui.theme import COLOR_ACCENT, COLOR_SUCCESS, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY


class _SpringValue:
    def __init__(
        self,
        initial: float = 0.0,
        damping_ratio: float = 1.0,
        response: float = 0.28,
    ) -> None:
        self.value = initial
        self.target = initial
        self.velocity = 0.0
        self._damping_ratio = max(0.2, damping_ratio)
        self._response = max(0.05, response)

    def set_target(self, target: float) -> None:
        self.target = target

    def snap(self, value: float) -> None:
        self.value = value
        self.target = value
        self.velocity = 0.0

    def step(self, dt: float) -> bool:
        clamped_dt = min(max(dt, 0.001), 0.032)
        omega = (2.0 * math.pi) / self._response
        stiffness = omega * omega
        damping = 2.0 * self._damping_ratio * omega

        displacement = self.value - self.target
        accel = (-stiffness * displacement) - (damping * self.velocity)
        self.velocity += accel * clamped_dt
        self.value += self.velocity * clamped_dt

        if abs(self.value - self.target) < 0.0015 and abs(self.velocity) < 0.005:
            self.value = self.target
            self.velocity = 0.0
            return False
        return True


def _lerp_color(start: QColor, end: QColor, t: float) -> QColor:
    clamped = max(0.0, min(1.0, t))
    return QColor(
        int(round(start.red() + (end.red() - start.red()) * clamped)),
        int(round(start.green() + (end.green() - start.green()) * clamped)),
        int(round(start.blue() + (end.blue() - start.blue()) * clamped)),
        int(round(start.alpha() + (end.alpha() - start.alpha()) * clamped)),
    )


class FluidToggleSwitch(QAbstractButton):
    def __init__(
        self,
        checked: bool = False,
        active_color: str = COLOR_SUCCESS,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._active_color = QColor(active_color)
        self._inactive_color = QColor("#3A3A44")
        self._pressed = False
        self._progress = _SpringValue(
            initial=1.0 if checked else 0.0,
            damping_ratio=0.86,
            response=0.22,
        )
        self._stretch = _SpringValue(
            initial=0.0,
            damping_ratio=1.0,
            response=0.14,
        )

        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(8)
        self._timer.timeout.connect(self._tick)

        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 22)
        super().setChecked(checked)
        self.toggled.connect(self._on_toggled)

    def sizeHint(self) -> QSize:
        return QSize(40, 22)

    def setChecked(self, checked: bool) -> None:
        was_blocked = self.signalsBlocked()
        super().setChecked(checked)
        target = 1.0 if checked else 0.0
        if was_blocked:
            self._progress.snap(target)
            self.update()
        else:
            self._progress.set_target(target)
            self._ensure_animating()

    def _on_toggled(self, checked: bool) -> None:
        self._progress.set_target(1.0 if checked else 0.0)
        self._ensure_animating()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._pressed = True
            self._stretch.set_target(1.0)
            self._ensure_animating()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._pressed:
            self._pressed = False
            self._stretch.set_target(0.0)
            self._ensure_animating()
        super().mouseReleaseEvent(event)

    def _ensure_animating(self) -> None:
        if not self._timer.isActive():
            self._clock.restart()
            self._timer.start()

    def _tick(self) -> None:
        dt = self._clock.restart() / 1000.0
        moving_a = self._progress.step(dt)
        moving_b = self._stretch.step(dt)
        self.update()
        if not (moving_a or moving_b):
            self._timer.stop()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        self._draw_track(painter, rect)
        self._draw_knob(painter, rect)

    def _draw_track(self, painter: QPainter, rect: QRectF) -> None:
        radius = rect.height() / 2.0
        t = max(0.0, min(1.0, self._progress.value))
        track_color = _lerp_color(self._inactive_color, self._active_color, t)
        if not self.isEnabled():
            track_color.setAlpha(110)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track_color)
        painter.drawRoundedRect(rect, radius, radius)

        painter.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, radius, radius)

    def _draw_knob(self, painter: QPainter, rect: QRectF) -> None:
        margin = 2.5
        base_diameter = rect.height() - (margin * 2.0)
        extra_w = 4.0 * max(0.0, min(1.0, self._stretch.value))
        knob_w = base_diameter + extra_w
        travel = rect.width() - (margin * 2.0) - knob_w
        knob_x = rect.left() + margin + (travel * self._progress.value)
        knob_rect = QRectF(knob_x, rect.top() + margin, knob_w, base_diameter)

        shadow_rect = knob_rect.translated(0.0, 1.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 70))
        painter.drawRoundedRect(shadow_rect, base_diameter / 2.0, base_diameter / 2.0)

        knob_color = QColor("#FFFFFF") if self.isEnabled() else QColor("#B0B0B8")
        painter.setBrush(knob_color)
        painter.drawRoundedRect(knob_rect, base_diameter / 2.0, base_diameter / 2.0)


class FluidSegmentedControl(QWidget):
    current_index_changed = Signal(int)

    def __init__(
        self,
        items: tuple[str, ...],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items = items
        self._current_index = 0
        self._hovered_index = -1
        self._pressed_index = -1
        self._indicator = _SpringValue(initial=0.0, damping_ratio=1.0, response=0.26)
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(8)
        self._timer.timeout.connect(self._tick)

        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)

    @property
    def current_index(self) -> int:
        return self._current_index

    def set_current_index(self, index: int, animate: bool = True) -> None:
        clamped = max(0, min(len(self._items) - 1, index))
        changed = clamped != self._current_index
        self._current_index = clamped
        if animate:
            self._indicator.set_target(float(clamped))
            self._ensure_animating()
        else:
            self._indicator.snap(float(clamped))
            self.update()
        if changed:
            self.current_index_changed.emit(clamped)

    def _index_at(self, pos: QPointF) -> int:
        if not self._items or self.width() <= 0:
            return 0
        seg_w = self.width() / len(self._items)
        return max(0, min(len(self._items) - 1, int(pos.x() / seg_w)))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self._index_at(event.position())
            self._pressed_index = idx
            self.set_current_index(idx, animate=True)
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._pressed_index = -1
        self.update()
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        idx = self._index_at(event.position())
        if idx != self._hovered_index:
            self._hovered_index = idx
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered_index = -1
        self._pressed_index = -1
        self.update()
        super().leaveEvent(event)

    def _ensure_animating(self) -> None:
        if not self._timer.isActive():
            self._clock.restart()
            self._timer.start()

    def _tick(self) -> None:
        dt = self._clock.restart() / 1000.0
        if not self._indicator.step(dt):
            self._timer.stop()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self._items:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        painter.setBrush(QColor("#141418"))
        painter.drawRoundedRect(outer, 10.0, 10.0)

        pad = 3.0
        seg_w = (outer.width() - (pad * 2.0)) / len(self._items)
        pill_x = outer.left() + pad + (self._indicator.value * seg_w)
        pill_rect = QRectF(pill_x, outer.top() + pad, seg_w, outer.height() - (pad * 2.0))

        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.setBrush(QColor("#2C2C34"))
        painter.drawRoundedRect(pill_rect, 7.5, 7.5)

        self._draw_segment_labels(painter, outer, pad, seg_w)

    def _draw_segment_labels(
        self,
        painter: QPainter,
        outer: QRectF,
        pad: float,
        seg_w: float,
    ) -> None:
        font = painter.font()
        font.setPointSizeF(9.0)
        for i, label in enumerate(self._items):
            seg_rect = QRectF(
                outer.left() + pad + (i * seg_w),
                outer.top() + pad,
                seg_w,
                outer.height() - (pad * 2.0),
            )
            is_selected = i == self._current_index
            is_hovered = i == self._hovered_index and not is_selected
            font.setWeight(font.Weight.DemiBold if is_selected else font.Weight.Medium)
            painter.setFont(font)

            if is_selected:
                text_color = QColor(COLOR_TEXT_PRIMARY)
            elif is_hovered:
                text_color = QColor("#D1D1D6")
            else:
                text_color = QColor(COLOR_TEXT_SECONDARY)

            painter.setPen(text_color)
            painter.drawText(seg_rect, Qt.AlignmentFlag.AlignCenter, label)


class FluidSlider(QSlider):
    def __init__(self, orientation: Qt.Orientation = Qt.Orientation.Horizontal) -> None:
        super().__init__(orientation)
        self._is_dragging = False
        self._is_hovered = False
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(22)

    def _value_from_x(self, x: float) -> int:
        margin = 9.0
        span = max(1.0, self.width() - (margin * 2.0))
        ratio = max(0.0, min(1.0, (x - margin) / span))
        return int(round(self.minimum() + ratio * (self.maximum() - self.minimum())))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._is_dragging = True
            self.setValue(self._value_from_x(event.position().x()))
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._is_dragging and self.isEnabled():
            self.setValue(self._value_from_x(event.position().x()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._is_dragging:
            self._is_dragging = False
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def enterEvent(self, event: QEnterEvent) -> None:
        self._is_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._is_hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        margin = 9.0
        cy = self.height() / 2.0
        track_w = max(1.0, self.width() - (margin * 2.0))
        value_span = max(1, self.maximum() - self.minimum())
        ratio = (self.value() - self.minimum()) / value_span
        knob_x = margin + (track_w * ratio)

        self._draw_slider_track(painter, margin, cy, track_w, knob_x)
        self._draw_slider_thumb(painter, knob_x, cy)

    def _draw_slider_track(
        self,
        painter: QPainter,
        track_left: float,
        cy: float,
        track_w: float,
        knob_x: float,
    ) -> None:
        track_h = 4.0
        groove_rect = QRectF(track_left, cy - (track_h / 2.0), track_w, track_h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 34 if self.isEnabled() else 18))
        painter.drawRoundedRect(groove_rect, track_h / 2.0, track_h / 2.0)

        fill_w = max(0.0, knob_x - track_left)
        if fill_w > 0.5:
            fill_rect = QRectF(track_left, cy - (track_h / 2.0), fill_w, track_h)
            fill_color = QColor(COLOR_ACCENT) if self.isEnabled() else QColor("#4A4A54")
            painter.setBrush(fill_color)
            painter.drawRoundedRect(fill_rect, track_h / 2.0, track_h / 2.0)

    def _draw_slider_thumb(self, painter: QPainter, knob_x: float, cy: float) -> None:
        radius = 7.5 if self._is_dragging else (7.0 if self._is_hovered else 6.5)
        painter.setBrush(QColor(0, 0, 0, 90))
        painter.drawEllipse(QPointF(knob_x, cy + 1.2), radius, radius)

        thumb_color = QColor("#FFFFFF") if self.isEnabled() else QColor("#8A8A94")
        painter.setBrush(thumb_color)
        painter.setPen(QPen(QColor(0, 0, 0, 35), 0.75))
        painter.drawEllipse(QPointF(knob_x, cy), radius, radius)


def create_studio_card() -> QFrame:
    card = QFrame()
    card.setObjectName("StudioCard")
    return card
