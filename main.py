from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from core.background import BackgroundProcessor
from core.capture import CameraCapture
from core.crop import FrameCropper
from core.face_tracker import FaceTracker
from core.output import VirtualCameraOutput
from core.pipeline import FilterPipeline
from core.presets_repo import PresetRepository
from ui.main_window import MainWindow
from ui.theme import apply_studio_theme, set_windows_app_user_model_id


def _resolve_app_subdir(folder_name: str) -> Path:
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


def _load_app_icon() -> QIcon:
    assets_dir = _resolve_app_subdir("assets")
    for filename in ("icon.ico", "icon.png"):
        candidate = assets_dir / filename
        if candidate.exists():
            return QIcon(str(candidate))
    return QIcon()


def main() -> int:
    set_windows_app_user_model_id()
    app = QApplication(sys.argv)
    app.setApplicationName("WebcamPro")
    apply_studio_theme(app)

    app_icon = _load_app_icon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    models_dir = _resolve_app_subdir("models")
    capture = CameraCapture()
    pipeline = FilterPipeline.create_default(models_dir=models_dir)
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
        app_icon=app_icon,
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
