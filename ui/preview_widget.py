"""Live video preview widget displaying the exact output frame with a crop border."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

FRAME_PADDING_PX = 12


class PreviewWidget(QWidget):
    """Renders the final output RGB frame with a crisp border indicating the output area."""

    def __init__(self) -> None:
        super().__init__()
        self._current_pixmap: QPixmap | None = None
        self._placeholder_text = "Sem sinal de vídeo"
        self._output_label = ""

        self.setMinimumSize(320, 180)
        # Ignored policy lets the user shrink the window freely regardless of frame size.
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

    def update_frame(self, frame_rgb: np.ndarray) -> None:
        """Convert an RGB numpy frame to QPixmap and trigger repaint."""
        height, width, channels = frame_rgb.shape
        bytes_per_line = channels * width
        image = QImage(
            frame_rgb.data,
            width,
            height,
            bytes_per_line,
            QImage.Format.Format_RGB888,
        )
        # QPixmap.fromImage copies pixel data into Qt-owned memory.
        self._current_pixmap = QPixmap.fromImage(image)
        self._output_label = f"{width}×{height}"
        self.update()

    def clear_preview(self, message: str = "Sem sinal de vídeo") -> None:
        """Clear the current frame and show a centered placeholder message."""
        self._current_pixmap = None
        self._output_label = ""
        self._placeholder_text = message
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Paint the dark canvas, exact scaled output frame, and crop output border."""
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.fillRect(self.rect(), QColor("#141414"))

        if self._current_pixmap is None:
            painter.setPen(QColor("#b0b0b0"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                self._placeholder_text,
            )
            return

        target_rect = self._compute_target_rect(self._current_pixmap.size())
        # SmoothTransformation avoids nearest-neighbor pixelation when scaling preview frames.
        scaled = self._current_pixmap.scaled(
            target_rect.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        painter.drawPixmap(target_rect.topLeft(), scaled)
        self._draw_output_frame_border(painter, target_rect)

    def _compute_target_rect(self, pixmap_size: QSize) -> QRect:
        """Compute the centered destination rectangle inside padded widget bounds."""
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

    def _draw_output_frame_border(self, painter: QPainter, target_rect: QRect) -> None:
        """Draw a crisp border and resolution badge indicating the exact output frame."""
        pen = QPen(QColor("#3b82f6"), 2)
        painter.setPen(pen)
        painter.drawRect(target_rect.adjusted(0, 0, -1, -1))

        if not self._output_label:
            return

        badge_rect = QRect(target_rect.left() + 8, target_rect.top() + 8, 92, 22)
        painter.fillRect(badge_rect, QColor(20, 20, 20, 190))
        painter.setPen(QColor("#e5e7eb"))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, self._output_label)
