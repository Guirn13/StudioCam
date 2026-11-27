"""Application entry point for WebcamPro."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from core.capture import CameraCapture
from core.crop import FrameCropper
from core.output import VirtualCameraOutput
from core.pipeline import FilterPipeline
from core.presets_repo import PresetRepository
from ui.main_window import MainWindow


def _resolve_presets_dir() -> Path:
    """Resolve the presets directory both in source runs and PyInstaller --onedir builds."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "presets"
    return Path(__file__).resolve().parent / "presets"


def main() -> int:
    """Initialize dependencies and run the Qt application event loop."""
    app = QApplication(sys.argv)
    capture = CameraCapture()
    pipeline = FilterPipeline.create_default()
    cropper = FrameCropper()
    virtual_cam = VirtualCameraOutput()
    preset_repo = PresetRepository(presets_dir=_resolve_presets_dir())
    preset_repo.ensure_default_presets()

    window = MainWindow(
        capture=capture,
        pipeline=pipeline,
        cropper=cropper,
        virtual_cam=virtual_cam,
        preset_repo=preset_repo,
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
