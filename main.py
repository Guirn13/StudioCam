"""Application entry point for WebcamPro."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from core.capture import CameraCapture
from core.crop import FrameCropper
from core.output import VirtualCameraOutput
from core.pipeline import FilterPipeline
from ui.main_window import MainWindow


def main() -> int:
    """Initialize dependencies and run the Qt application event loop."""
    app = QApplication(sys.argv)
    capture = CameraCapture()
    pipeline = FilterPipeline.create_default()
    cropper = FrameCropper()
    virtual_cam = VirtualCameraOutput()
    window = MainWindow(
        capture=capture,
        pipeline=pipeline,
        cropper=cropper,
        virtual_cam=virtual_cam,
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
