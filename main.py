"""Application entry point for WebcamPro."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from core.background import BackgroundProcessor
from core.capture import CameraCapture
from core.crop import FrameCropper
from core.face_tracker import FaceTracker
from core.output import VirtualCameraOutput
from core.pipeline import FilterPipeline
from core.presets_repo import PresetRepository
from ui.main_window import MainWindow


def _resolve_app_subdir(folder_name: str) -> Path:
    """Resolve a data directory both in source runs and PyInstaller --onedir builds."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        direct = exe_dir / folder_name
        if direct.exists():
            return direct
        internal = exe_dir / "_internal" / folder_name
        if internal.exists():
            return internal
        return direct
    return Path(__file__).resolve().parent / folder_name


def main() -> int:
    """Initialize dependencies and run the Qt application event loop."""
    app = QApplication(sys.argv)
    models_dir = _resolve_app_subdir("models")
    capture = CameraCapture()
    pipeline = FilterPipeline.create_default()
    face_tracker = FaceTracker(model_path=models_dir / "blaze_face_short_range.tflite")
    cropper = FrameCropper(face_tracker=face_tracker)
    background = BackgroundProcessor(
        model_path=models_dir / "selfie_segmenter.tflite"
    )
    virtual_cam = VirtualCameraOutput()
    preset_repo = PresetRepository(presets_dir=_resolve_app_subdir("presets"))
    preset_repo.ensure_default_presets()

    window = MainWindow(
        capture=capture,
        pipeline=pipeline,
        cropper=cropper,
        background=background,
        virtual_cam=virtual_cam,
        preset_repo=preset_repo,
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
