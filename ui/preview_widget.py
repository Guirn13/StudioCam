from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from ui.theme import COLOR_CANVAS, COLOR_SUCCESS, COLOR_TEXT_SECONDARY, COLOR_WARNING

FRAME_PADDING_PX = 20
FRAME_RADIUS_PX = 12.0


class PreviewWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._current_pixmap: QPixmap | None = None
        self._placeholder_text = "Sem sinal de vídeo"
        self._output_label = ""
        self._fps_value = 0.0
        self._virtual_cam_active = False
        self._is_comparing = False

        self.setMinimumSize(320, 180)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

    def update_frame(self, frame_rgb: np.ndarray) -> None:
        height, width, channels = frame_rgb.shape
        bytes_per_line = channels * width
        image = QImage(
            frame_rgb.data,
            width,
            height,
            bytes_per_line,
            QImage.Format.Format_RGB888,
        )
        self._current_pixmap = QPixmap.fromImage(image)
        self._output_label = f"{width}×{height}"
        self.update()

    def clear_preview(self, message: str = "Sem sinal de vídeo") -> None:
        self._current_pixmap = None
        self._output_label = ""
        self._placeholder_text = message
        self.update()

    def set_virtual_cam_active(self, active: bool) -> None:
        if self._virtual_cam_active != active:
            self._virtual_cam_active = active
            self.update()

    def set_fps(self, fps: float) -> None:
        self._fps_value = max(0.0, fps)

    def set_comparing(self, comparing: bool) -> None:
        if self._is_comparing != comparing:
            self._is_comparing = comparing
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.fillRect(self.rect(), QColor(COLOR_CANVAS))

        if self._current_pixmap is None:
            self._draw_placeholder(painter)
            return

        target_rect = self._compute_target_rect(self._current_pixmap.size())
        scaled = self._current_pixmap.scaled(
            target_rect.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        frame_rect_f = QRectF(target_rect)
        clip_path = QPainterPath()
        clip_path.addRoundedRect(frame_rect_f, FRAME_RADIUS_PX, FRAME_RADIUS_PX)

        painter.save()
        painter.setClipPath(clip_path)
        painter.drawPixmap(target_rect.topLeft(), scaled)
        painter.restore()

        self._draw_frame_border(painter, frame_rect_f)
        self._draw_hud_badges(painter, target_rect)

    def _draw_placeholder(self, painter: QPainter) -> None:
        box = QRectF(self.rect()).adjusted(28, 28, -28, -28)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        painter.setBrush(QColor("#111115"))
        painter.drawRoundedRect(box, FRAME_RADIUS_PX, FRAME_RADIUS_PX)

        painter.setPen(QColor(COLOR_TEXT_SECONDARY))
        font = painter.font()
        font.setPointSizeF(10.5)
        font.setWeight(QFont.Weight.Medium)
        painter.setFont(font)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self._placeholder_text)

    def _compute_target_rect(self, pixmap_size: QSize) -> QRect:
        avail_w = max(1, self.width() - (FRAME_PADDING_PX * 2))
        avail_h = max(1, self.height() - (FRAME_PADDING_PX * 2))
        fitted = pixmap_size.scaled(
            avail_w,
            avail_h,
            Qt.AspectRatioMode.KeepAspectRatio,
        )
        x = (self.width() - fitted.width()) // 2
        y = (self.height() - fitted.height()) // 2
        return QRect(x, y, fitted.width(), fitted.height())

    def _draw_frame_border(self, painter: QPainter, frame_rect: QRectF) -> None:
        if self._virtual_cam_active:
            border_color = QColor(COLOR_SUCCESS)
            border_color.setAlpha(185)
            pen = QPen(border_color, 1.8)
        else:
            pen = QPen(QColor(255, 255, 255, 36), 1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(
            frame_rect.adjusted(0.5, 0.5, -0.5, -0.5),
            FRAME_RADIUS_PX,
            FRAME_RADIUS_PX,
        )

    def _draw_hud_badges(self, painter: QPainter, target_rect: QRect) -> None:
        font = painter.font()
        font.setPointSizeF(8.5)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = QFontMetrics(font)

        if self._output_label:
            self._draw_status_pill(painter, target_rect, metrics)
        if self._is_comparing:
            self._draw_compare_badge(painter, target_rect, metrics)

    def _draw_status_pill(
        self,
        painter: QPainter,
        target_rect: QRect,
        metrics: QFontMetrics,
    ) -> None:
        parts: list[str] = []
        if self._virtual_cam_active:
            parts.append("AO VIVO")
        parts.append(self._output_label)
        if self._fps_value > 0:
            parts.append(f"{self._fps_value:.1f} fps")
        hud_text = "  ·  ".join(parts)

        dot_space = 14 if self._virtual_cam_active else 0
        pill_w = metrics.horizontalAdvance(hud_text) + 22 + dot_space
        pill_h = 26
        pill_rect = QRectF(
            target_rect.left() + 12,
            target_rect.top() + 12,
            pill_w,
            pill_h,
        )

        painter.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
        painter.setBrush(QColor(18, 18, 22, 195))
        painter.drawRoundedRect(pill_rect, pill_h / 2.0, pill_h / 2.0)

        text_left = pill_rect.left() + 11
        if self._virtual_cam_active:
            dot_center = QPointF(pill_rect.left() + 14, pill_rect.center().y())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(COLOR_SUCCESS))
            painter.drawEllipse(dot_center, 3.6, 3.6)
            text_left += dot_space

        text_rect = QRectF(
            text_left,
            pill_rect.top(),
            pill_rect.right() - text_left - 10,
            pill_h,
        )
        painter.setPen(QColor("#F5F5F7"))
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            hud_text,
        )

    @staticmethod
    def _draw_compare_badge(
        painter: QPainter,
        target_rect: QRect,
        metrics: QFontMetrics,
    ) -> None:
        label = "ORIGINAL"
        badge_w = metrics.horizontalAdvance(label) + 22
        badge_h = 26
        badge_rect = QRectF(
            target_rect.right() - badge_w - 12,
            target_rect.top() + 12,
            badge_w,
            badge_h,
        )
        painter.setPen(QPen(QColor(COLOR_WARNING), 1.0))
        painter.setBrush(QColor(36, 26, 12, 210))
        painter.drawRoundedRect(badge_rect, badge_h / 2.0, badge_h / 2.0)
        painter.setPen(QColor("#FFD60A"))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, label)
