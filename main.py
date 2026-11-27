"""Application entry point for WebcamPro."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from core.capture import CameraCapture
from ui.main_window import MainWindow


def main() -> int:
    """Initialize dependencies and run the Qt application event loop."""
    app = QApplication(sys.argv)
    capture = CameraCapture()
    window = MainWindow(capture=capture)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
