"""Live video preview widget with smooth aspect-ratio preserving resize."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QResizeEvent
from PySide6.QtWidgets import QLabel, QSizePolicy


class PreviewWidget(QLabel):
    """Displays live RGB frames without blocking or distorting on window resize."""

    def __init__(self) -> None:
        super().__init__("Sem sinal de vídeo")
        self._current_pixmap: QPixmap | None = None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(320, 180)
        # Ignored policy lets the user shrink the window freely regardless of pixmap size.
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setStyleSheet("background-color: #141414; color: #b0b0b0; font-size: 14px;")

    def update_frame(self, frame_rgb: np.ndarray) -> None:
        """Convert an RGB numpy frame to QPixmap and render it."""
        height, width, channels = frame_rgb.shape
        bytes_per_line = channels * width
        image = QImage(
            frame_rgb.data,
            width,
            height,
            bytes_per_line,
            QImage.Format.Format_RGB888,
        )
        # QPixmap.fromImage copies pixel data into Qt-owned memory, keeping frame_rgb safe to release.
        self._current_pixmap = QPixmap.fromImage(image)
        self._render_scaled_pixmap()

    def clear_preview(self, message: str = "Sem sinal de vídeo") -> None:
        """Clear the current frame and show a placeholder message."""
        self._current_pixmap = None
        self.clear()
        self.setText(message)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Rescale the cached pixmap when the widget is resized."""
        super().resizeEvent(event)
        self._render_scaled_pixmap()

    def _render_scaled_pixmap(self) -> None:
        """Draw the cached pixmap fitted to the current widget bounds."""
        if self._current_pixmap is None:
            return

        # FastTransformation keeps interactive window resizing smooth at 30+ fps.
        scaled = self._current_pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self.setPixmap(scaled)
