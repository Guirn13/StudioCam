from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.crop import (
    TRACKING_DEFAULT_WIDESCREEN_ZOOM,
    CropConfig,
    compute_crop_rect,
    compute_output_size,
    ensure_tracking_headroom,
)
from core.exceptions import InvalidPresetError, PresetNotFoundError
from core.math_utils import clamp, make_even, make_odd
from core.presets_repo import Preset, PresetRepository


class TestMathUtils(unittest.TestCase):
    def test_clamp_bounds(self) -> None:
        self.assertEqual(clamp(5, 0, 10), 5.0)
        self.assertEqual(clamp(-3, 0, 10), 0.0)
        self.assertEqual(clamp(99, 0, 10), 10.0)

    def test_make_even(self) -> None:
        self.assertEqual(make_even(1280), 1280)
        self.assertEqual(make_even(1281), 1280)
        self.assertEqual(make_even(1), 2)

    def test_make_odd(self) -> None:
        self.assertEqual(make_odd(3), 3)
        self.assertEqual(make_odd(4), 5)


class TestCropDomain(unittest.TestCase):
    def test_crop_config_sanitizes_invalid_values(self) -> None:
        cfg = CropConfig.from_dict(
            {
                "aspect_mode": "invalid",
                "output_quality": "4k",
                "custom_width": 9999,
                "custom_height": 101,
                "zoom": 10.0,
                "offset_x": -5.0,
                "offset_y": 5.0,
                "face_tracking_smoothing": 2.0,
            }
        )
        self.assertEqual(cfg.aspect_mode, "16:9")
        self.assertEqual(cfg.output_quality, "720p")
        self.assertEqual(cfg.custom_width, 3840)
        self.assertEqual(cfg.custom_height, 160)
        self.assertEqual(cfg.zoom, 3.0)
        self.assertEqual(cfg.offset_x, -1.0)
        self.assertEqual(cfg.offset_y, 1.0)
        self.assertEqual(cfg.face_tracking_smoothing, 0.95)

    def test_compute_output_size_presets_and_custom(self) -> None:
        self.assertEqual(
            compute_output_size(CropConfig(aspect_mode="16:9", output_quality="720p")),
            (1280, 720),
        )
        self.assertEqual(
            compute_output_size(CropConfig(aspect_mode="16:9", output_quality="1080p")),
            (1920, 1080),
        )
        self.assertEqual(
            compute_output_size(CropConfig(aspect_mode="9:16", output_quality="720p")),
            (720, 1280),
        )
        self.assertEqual(
            compute_output_size(
                CropConfig(aspect_mode="custom", custom_width=1001, custom_height=601)
            ),
            (1000, 600),
        )

    def test_compute_crop_rect_zoom_and_pan(self) -> None:
        centered = compute_crop_rect(1920, 1080, CropConfig(aspect_mode="16:9", zoom=2.0))
        self.assertEqual((centered.width, centered.height), (960, 540))
        self.assertEqual((centered.x, centered.y), (480, 270))

        top_left = compute_crop_rect(
            1920, 1080, CropConfig(aspect_mode="16:9", zoom=2.0, offset_x=-1.0, offset_y=-1.0)
        )
        self.assertEqual((top_left.x, top_left.y), (0, 0))

    def test_ensure_tracking_headroom_bumps_widescreen_zoom(self) -> None:
        cfg = CropConfig(aspect_mode="16:9", zoom=1.0, face_tracking_enabled=True)
        adjusted = ensure_tracking_headroom(cfg)
        self.assertEqual(adjusted.zoom, TRACKING_DEFAULT_WIDESCREEN_ZOOM)


class TestPresetRepository(unittest.TestCase):
    def test_crud_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = PresetRepository(Path(tmp))
            repo.ensure_default_presets()

            names = repo.list_presets()
            self.assertIn("Reunião", names)
            self.assertIn("Live", names)
            self.assertIn("Pouca luz", names)

            custom = Preset(
                name="Estudio",
                filters={"sharpen": {"enabled": True, "amount": 0.6}},
                crop=CropConfig(aspect_mode="16:9", output_quality="1080p"),
            )
            repo.save(custom)
            loaded = repo.load("Estudio")
            self.assertEqual(loaded.name, "Estudio")
            self.assertEqual(loaded.crop.output_quality, "1080p")

            renamed = repo.rename("Estudio", "Estudio Pro")
            self.assertEqual(renamed.name, "Estudio Pro")
            with self.assertRaises(PresetNotFoundError):
                repo.load("Estudio")

            repo.delete("Estudio Pro")
            with self.assertRaises(PresetNotFoundError):
                repo.load("Estudio Pro")

            with self.assertRaises(InvalidPresetError):
                repo.save(Preset(name="invalido/nome", filters={}, crop=CropConfig()))


if __name__ == "__main__":
    unittest.main()
