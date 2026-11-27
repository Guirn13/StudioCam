"""Repository pattern for JSON preset persistence, validation, and import/export."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.background import BackgroundConfig
from core.crop import CropConfig
from core.exceptions import InvalidPresetError, PresetNotFoundError

INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass(frozen=True)
class Preset:
    """Immutable preset containing filter, crop/output, and background configuration."""

    name: str
    filters: dict[str, dict[str, Any]]
    crop: CropConfig
    background: BackgroundConfig = field(default_factory=BackgroundConfig)

    def to_dict(self) -> dict[str, Any]:
        """Serialize preset to a JSON-compatible dictionary."""
        return {
            "name": self.name,
            "filters": self.filters,
            "crop": self.crop.to_dict(),
            "background": self.background.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], fallback_name: str = "") -> Preset:
        """Validate and deserialize a Preset from a dictionary."""
        if not isinstance(data, dict):
            raise InvalidPresetError("O arquivo de preset deve conter um objeto JSON.")

        raw_name = str(data.get("name") or fallback_name).strip()
        if not raw_name:
            raise InvalidPresetError("O preset não possui um nome válido.")

        raw_filters = data.get("filters")
        if not isinstance(raw_filters, dict):
            raise InvalidPresetError("O campo 'filters' do preset é inválido ou ausente.")

        filters_clean: dict[str, dict[str, Any]] = {}
        for key, value in raw_filters.items():
            if not isinstance(key, str) or not isinstance(value, dict):
                raise InvalidPresetError(f"Configuração inválida para o filtro '{key}'.")
            filters_clean[key] = dict(value)

        raw_crop = data.get("crop", {})
        if not isinstance(raw_crop, dict):
            raise InvalidPresetError("O campo 'crop' do preset é inválido.")

        try:
            crop = CropConfig.from_dict(raw_crop)
        except (TypeError, ValueError) as exc:
            raise InvalidPresetError(f"Parâmetros de recorte inválidos: {exc}") from exc

        raw_background = data.get("background", {})
        if not isinstance(raw_background, dict):
            raise InvalidPresetError("O campo 'background' do preset é inválido.")

        try:
            background = BackgroundConfig.from_dict(raw_background)
        except (TypeError, ValueError) as exc:
            raise InvalidPresetError(f"Parâmetros de fundo inválidos: {exc}") from exc

        return cls(name=raw_name, filters=filters_clean, crop=crop, background=background)


def _build_default_presets() -> tuple[Preset, ...]:
    """Return the three built-in presets shipped with WebcamPro."""
    return (
        Preset(
            name="Reunião",
            filters={
                "denoise": {"enabled": False, "strength": 25.0},
                "brightness_contrast": {"enabled": True, "brightness": 6.0, "contrast": 1.08},
                "white_balance": {"enabled": False, "temperature": 0.0, "tint": 0.0},
                "saturation": {"enabled": True, "saturation": 1.05},
                "clahe": {"enabled": False, "clip_limit": 2.0, "tile_size": 8},
                "sharpen": {"enabled": True, "amount": 0.45, "radius": 1.0},
            },
            crop=CropConfig(aspect_mode="16:9", output_quality="720p"),
        ),
        Preset(
            name="Live",
            filters={
                "denoise": {"enabled": True, "strength": 25.0},
                "brightness_contrast": {"enabled": True, "brightness": 4.0, "contrast": 1.15},
                "white_balance": {"enabled": True, "temperature": 4.0, "tint": 0.0},
                "saturation": {"enabled": True, "saturation": 1.20},
                "clahe": {"enabled": True, "clip_limit": 1.8, "tile_size": 8},
                "sharpen": {"enabled": True, "amount": 0.85, "radius": 1.0},
            },
            crop=CropConfig(aspect_mode="16:9", output_quality="1080p"),
        ),
        Preset(
            name="Pouca luz",
            filters={
                "denoise": {"enabled": True, "strength": 65.0},
                "brightness_contrast": {"enabled": True, "brightness": 22.0, "contrast": 1.12},
                "white_balance": {"enabled": False, "temperature": 0.0, "tint": 0.0},
                "saturation": {"enabled": True, "saturation": 1.05},
                "clahe": {"enabled": True, "clip_limit": 3.0, "tile_size": 8},
                "sharpen": {"enabled": True, "amount": 0.35, "radius": 1.0},
            },
            crop=CropConfig(aspect_mode="16:9", output_quality="720p"),
        ),
    )


class PresetRepository:
    """Manages reading, writing, renaming, deleting, and importing/exporting JSON presets."""

    def __init__(self, presets_dir: Path) -> None:
        self._presets_dir = presets_dir
        self._presets_dir.mkdir(parents=True, exist_ok=True)

    @property
    def presets_dir(self) -> Path:
        """Return the directory where preset JSON files are stored."""
        return self._presets_dir

    def ensure_default_presets(self) -> None:
        """Create default presets if no JSON files exist yet (or missing defaults)."""
        for preset in _build_default_presets():
            path = self._preset_path(preset.name)
            if not path.exists():
                self.save(preset)

    def list_presets(self) -> list[str]:
        """Return sorted preset names found in the presets directory."""
        names: list[str] = []
        for path in sorted(self._presets_dir.glob("*.json")):
            try:
                preset = self._read_file(path)
                names.append(preset.name)
            except InvalidPresetError:
                continue
        return sorted(names, key=str.casefold)

    def load(self, name: str) -> Preset:
        """Load and validate a preset by name."""
        path = self._preset_path(name)
        if not path.exists():
            raise PresetNotFoundError(f"Preset '{name}' não encontrado.")
        return self._read_file(path)

    def save(self, preset: Preset) -> None:
        """Persist a preset to disk as UTF-8 JSON."""
        clean_name = self._validate_name(preset.name)
        normalized = Preset(
            name=clean_name,
            filters=preset.filters,
            crop=preset.crop,
            background=preset.background,
        )
        path = self._preset_path(clean_name)
        self._write_file(path, normalized)

    def rename(self, old_name: str, new_name: str) -> Preset:
        """Rename an existing preset and update its stored JSON name."""
        clean_new = self._validate_name(new_name)
        old_path = self._preset_path(old_name)
        if not old_path.exists():
            raise PresetNotFoundError(f"Preset '{old_name}' não encontrado.")

        new_path = self._preset_path(clean_new)
        if new_path.exists() and new_path.resolve() != old_path.resolve():
            raise InvalidPresetError(f"Já existe um preset chamado '{clean_new}'.")

        existing = self._read_file(old_path)
        renamed = Preset(
            name=clean_new,
            filters=existing.filters,
            crop=existing.crop,
            background=existing.background,
        )
        self._write_file(new_path, renamed)
        if new_path.resolve() != old_path.resolve():
            old_path.unlink()
        return renamed

    def delete(self, name: str) -> None:
        """Delete a preset JSON file from the repository."""
        path = self._preset_path(name)
        if not path.exists():
            raise PresetNotFoundError(f"Preset '{name}' não encontrado.")
        path.unlink()

    def export_preset(self, name: str, destination: Path) -> None:
        """Export an existing preset to an external JSON file path."""
        preset = self.load(name)
        self._write_file(destination, preset)

    def import_preset(self, source: Path) -> Preset:
        """Validate an external JSON preset file and save it into the repository."""
        if not source.exists():
            raise PresetNotFoundError(f"Arquivo '{source}' não encontrado.")
        preset = self._read_file(source)
        self.save(preset)
        return preset

    def _validate_name(self, name: str) -> str:
        clean = name.strip()
        if not clean:
            raise InvalidPresetError("O nome do preset não pode ser vazio.")
        if INVALID_FILENAME_CHARS.search(clean) or clean in (".", ".."):
            raise InvalidPresetError(
                "O nome do preset contém caracteres inválidos para arquivo."
            )
        return clean

    def _preset_path(self, name: str) -> Path:
        clean = self._validate_name(name)
        return self._presets_dir / f"{clean}.json"

    def _read_file(self, path: Path) -> Preset:
        try:
            content = path.read_text(encoding="utf-8")
            data = json.loads(content)
        except (OSError, json.JSONDecodeError) as exc:
            raise InvalidPresetError(
                f"Não foi possível ler o preset '{path.name}': {exc}"
            ) from exc
        return Preset.from_dict(data, fallback_name=path.stem)

    def _write_file(self, path: Path, preset: Preset) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(preset.to_dict(), indent=2, ensure_ascii=False)
            path.write_text(serialized + "\n", encoding="utf-8")
        except OSError as exc:
            raise InvalidPresetError(
                f"Não foi possível salvar o preset '{preset.name}': {exc}"
            ) from exc
