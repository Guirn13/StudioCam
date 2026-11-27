"""Image processing filters implementing the Strategy pattern in pure OpenCV/NumPy."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np


@dataclass(frozen=True)
class FilterParameterSpec:
    """Declarative metadata for a numeric filter parameter."""

    key: str
    label: str
    min_value: float
    max_value: float
    step: float
    default: float
    unit: str = ""


class Filter(ABC):
    """Abstract Strategy interface for all real-time video filters."""

    name: str
    display_name: str
    enabled: bool

    def __init__(self, name: str, display_name: str, enabled: bool = False) -> None:
        self.name = name
        self.display_name = display_name
        self.enabled = enabled

    @abstractmethod
    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        """Apply the filter to a BGR frame and return the processed BGR frame."""

    @abstractmethod
    def parameter_specs(self) -> tuple[FilterParameterSpec, ...]:
        """Return parameter descriptors used by the UI and validation."""

    @abstractmethod
    def get_parameter(self, key: str) -> float:
        """Return the current numeric value of a parameter."""

    @abstractmethod
    def set_parameter(self, key: str, value: float) -> None:
        """Update a parameter value, clamping it to its valid range."""

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """Serialize filter state for preset storage."""

    @abstractmethod
    def from_dict(self, data: dict[str, Any]) -> None:
        """Restore filter state from a serialized dictionary."""


def _clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(max_value, float(value)))


def _build_scale_lut(scale: float) -> np.ndarray:
    """Build a 256-entry uint8 lookup table for fast per-channel scaling."""
    values = np.arange(256, dtype=np.float32) * scale
    return np.clip(values, 0.0, 255.0).astype(np.uint8)


class DenoiseFilter(Filter):
    """Edge-preserving noise reduction using a fast bilateral filter."""

    _SPECS: tuple[FilterParameterSpec, ...] = (
        FilterParameterSpec("strength", "Intensidade", 0.0, 100.0, 5.0, 35.0),
    )

    def __init__(self, enabled: bool = False, strength: float = 35.0) -> None:
        super().__init__(name="denoise", display_name="Redução de Ruído", enabled=enabled)
        self.strength: float = _clamp(strength, 0.0, 100.0)

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        if self.strength <= 0.0:
            return frame_bgr
        # Bilateral filter with d=5 stays real-time at 720p (unlike fastNlMeansDenoisingColored).
        sigma = 10.0 + (self.strength * 0.9)
        return cv2.bilateralFilter(frame_bgr, d=5, sigmaColor=sigma, sigmaSpace=sigma)

    def parameter_specs(self) -> tuple[FilterParameterSpec, ...]:
        return self._SPECS

    def get_parameter(self, key: str) -> float:
        if key == "strength":
            return self.strength
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def set_parameter(self, key: str, value: float) -> None:
        if key == "strength":
            self.strength = _clamp(value, 0.0, 100.0)
            return
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def to_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "strength": self.strength}

    def from_dict(self, data: dict[str, Any]) -> None:
        self.enabled = bool(data.get("enabled", False))
        self.strength = _clamp(float(data.get("strength", 35.0)), 0.0, 100.0)


class BrightnessContrastFilter(Filter):
    """Adjusts global brightness (beta) and contrast (alpha)."""

    _SPECS: tuple[FilterParameterSpec, ...] = (
        FilterParameterSpec("brightness", "Brilho", -100.0, 100.0, 1.0, 0.0),
        FilterParameterSpec("contrast", "Contraste", 0.5, 2.0, 0.05, 1.0, "x"),
    )

    def __init__(
        self,
        enabled: bool = False,
        brightness: float = 0.0,
        contrast: float = 1.0,
    ) -> None:
        super().__init__(
            name="brightness_contrast",
            display_name="Brilho / Contraste",
            enabled=enabled,
        )
        self.brightness: float = _clamp(brightness, -100.0, 100.0)
        self.contrast: float = _clamp(contrast, 0.5, 2.0)

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        if self.brightness == 0.0 and self.contrast == 1.0:
            return frame_bgr
        return cv2.convertScaleAbs(
            frame_bgr,
            alpha=self.contrast,
            beta=self.brightness,
        )

    def parameter_specs(self) -> tuple[FilterParameterSpec, ...]:
        return self._SPECS

    def get_parameter(self, key: str) -> float:
        if key == "brightness":
            return self.brightness
        if key == "contrast":
            return self.contrast
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def set_parameter(self, key: str, value: float) -> None:
        if key == "brightness":
            self.brightness = _clamp(value, -100.0, 100.0)
            return
        if key == "contrast":
            self.contrast = _clamp(value, 0.5, 2.0)
            return
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "brightness": self.brightness,
            "contrast": self.contrast,
        }

    def from_dict(self, data: dict[str, Any]) -> None:
        self.enabled = bool(data.get("enabled", False))
        self.brightness = _clamp(float(data.get("brightness", 0.0)), -100.0, 100.0)
        self.contrast = _clamp(float(data.get("contrast", 1.0)), 0.5, 2.0)


class WhiteBalanceFilter(Filter):
    """Adjusts color temperature (warm/cool) and green-magenta tint via LUTs."""

    _SPECS: tuple[FilterParameterSpec, ...] = (
        FilterParameterSpec("temperature", "Temperatura", -50.0, 50.0, 1.0, 0.0),
        FilterParameterSpec("tint", "Matiz (Tint)", -50.0, 50.0, 1.0, 0.0),
    )

    def __init__(
        self,
        enabled: bool = False,
        temperature: float = 0.0,
        tint: float = 0.0,
    ) -> None:
        super().__init__(
            name="white_balance",
            display_name="Balanço de Branco",
            enabled=enabled,
        )
        self.temperature: float = _clamp(temperature, -50.0, 50.0)
        self.tint: float = _clamp(tint, -50.0, 50.0)
        self._lut_cache_key: tuple[float, float] | None = None
        self._lut_bgr: np.ndarray | None = None

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        if self.temperature == 0.0 and self.tint == 0.0:
            return frame_bgr
        lut = self._get_lut()
        return cv2.LUT(frame_bgr, lut)

    def parameter_specs(self) -> tuple[FilterParameterSpec, ...]:
        return self._SPECS

    def get_parameter(self, key: str) -> float:
        if key == "temperature":
            return self.temperature
        if key == "tint":
            return self.tint
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def set_parameter(self, key: str, value: float) -> None:
        if key == "temperature":
            self.temperature = _clamp(value, -50.0, 50.0)
            return
        if key == "tint":
            self.tint = _clamp(value, -50.0, 50.0)
            return
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "temperature": self.temperature,
            "tint": self.tint,
        }

    def from_dict(self, data: dict[str, Any]) -> None:
        self.enabled = bool(data.get("enabled", False))
        self.temperature = _clamp(float(data.get("temperature", 0.0)), -50.0, 50.0)
        self.tint = _clamp(float(data.get("tint", 0.0)), -50.0, 50.0)

    def _get_lut(self) -> np.ndarray:
        key = (self.temperature, self.tint)
        if self._lut_bgr is not None and self._lut_cache_key == key:
            return self._lut_bgr

        temp_delta = self.temperature / 100.0
        tint_delta = self.tint / 100.0
        blue_lut = _build_scale_lut(max(0.2, 1.0 - temp_delta))
        green_lut = _build_scale_lut(max(0.2, 1.0 + tint_delta))
        red_lut = _build_scale_lut(max(0.2, 1.0 + temp_delta))

        self._lut_bgr = np.dstack((blue_lut, green_lut, red_lut))
        self._lut_cache_key = key
        return self._lut_bgr


class SaturationFilter(Filter):
    """Scales color saturation in HSV space using a fast 256-entry LUT."""

    _SPECS: tuple[FilterParameterSpec, ...] = (
        FilterParameterSpec("saturation", "Saturação", 0.0, 2.0, 0.05, 1.0, "x"),
    )

    def __init__(self, enabled: bool = False, saturation: float = 1.0) -> None:
        super().__init__(name="saturation", display_name="Saturação", enabled=enabled)
        self.saturation: float = _clamp(saturation, 0.0, 2.0)
        self._cached_value: float | None = None
        self._lut: np.ndarray | None = None

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        if self.saturation == 1.0:
            return frame_bgr
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        hsv[:, :, 1] = cv2.LUT(hsv[:, :, 1], self._get_lut())
        return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)

    def parameter_specs(self) -> tuple[FilterParameterSpec, ...]:
        return self._SPECS

    def get_parameter(self, key: str) -> float:
        if key == "saturation":
            return self.saturation
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def set_parameter(self, key: str, value: float) -> None:
        if key == "saturation":
            self.saturation = _clamp(value, 0.0, 2.0)
            return
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def to_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "saturation": self.saturation}

    def from_dict(self, data: dict[str, Any]) -> None:
        self.enabled = bool(data.get("enabled", False))
        self.saturation = _clamp(float(data.get("saturation", 1.0)), 0.0, 2.0)

    def _get_lut(self) -> np.ndarray:
        if self._lut is None or self._cached_value != self.saturation:
            self._lut = _build_scale_lut(self.saturation)
            self._cached_value = self.saturation
        return self._lut


class ClaheFilter(Filter):
    """Local contrast enhancement on the LAB luminance channel (CLAHE)."""

    _SPECS: tuple[FilterParameterSpec, ...] = (
        FilterParameterSpec("clip_limit", "Limite de Contraste", 0.5, 6.0, 0.25, 2.0),
        FilterParameterSpec("tile_size", "Grade", 4.0, 16.0, 2.0, 8.0),
    )

    def __init__(
        self,
        enabled: bool = False,
        clip_limit: float = 2.0,
        tile_size: int = 8,
    ) -> None:
        super().__init__(name="clahe", display_name="CLAHE (Contraste Local)", enabled=enabled)
        self.clip_limit: float = _clamp(clip_limit, 0.5, 6.0)
        self.tile_size: int = int(_clamp(tile_size, 4.0, 16.0))
        self._cached_key: tuple[float, int] | None = None
        self._clahe: cv2.CLAHE | None = None

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        lab = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2LAB)
        lab[:, :, 0] = self._get_clahe().apply(lab[:, :, 0])
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    def parameter_specs(self) -> tuple[FilterParameterSpec, ...]:
        return self._SPECS

    def get_parameter(self, key: str) -> float:
        if key == "clip_limit":
            return self.clip_limit
        if key == "tile_size":
            return float(self.tile_size)
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def set_parameter(self, key: str, value: float) -> None:
        if key == "clip_limit":
            self.clip_limit = _clamp(value, 0.5, 6.0)
            return
        if key == "tile_size":
            self.tile_size = int(_clamp(value, 4.0, 16.0))
            return
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "clip_limit": self.clip_limit,
            "tile_size": self.tile_size,
        }

    def from_dict(self, data: dict[str, Any]) -> None:
        self.enabled = bool(data.get("enabled", False))
        self.clip_limit = _clamp(float(data.get("clip_limit", 2.0)), 0.5, 6.0)
        self.tile_size = int(_clamp(float(data.get("tile_size", 8.0)), 4.0, 16.0))

    def _get_clahe(self) -> cv2.CLAHE:
        key = (self.clip_limit, self.tile_size)
        if self._clahe is None or self._cached_key != key:
            self._clahe = cv2.createCLAHE(
                clipLimit=self.clip_limit,
                tileGridSize=(self.tile_size, self.tile_size),
            )
            self._cached_key = key
        return self._clahe


class SharpenFilter(Filter):
    """Luminance-only unsharp mask + local clarity for crisp details without color noise."""

    _SPECS: tuple[FilterParameterSpec, ...] = (
        FilterParameterSpec("amount", "Intensidade", 0.0, 2.5, 0.1, 0.8),
        FilterParameterSpec("radius", "Raio", 0.5, 3.0, 0.25, 1.0),
        FilterParameterSpec("clarity", "Clareza (Micro-contraste)", 0.0, 1.5, 0.05, 0.25),
    )

    def __init__(
        self,
        enabled: bool = False,
        amount: float = 0.8,
        radius: float = 1.0,
        clarity: float = 0.25,
    ) -> None:
        super().__init__(name="sharpen", display_name="Nitidez & Clareza", enabled=enabled)
        self.amount: float = _clamp(amount, 0.0, 2.5)
        self.radius: float = _clamp(radius, 0.5, 3.0)
        self.clarity: float = _clamp(clarity, 0.0, 1.5)

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        if self.amount <= 0.0 and self.clarity <= 0.0:
            return frame_bgr

        # Sharpening only the Y luminance channel avoids chromatic halos and color noise.
        ycrcb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2YCrCb)
        y_channel = ycrcb[:, :, 0]

        if self.clarity > 0.0:
            broad_blur = cv2.GaussianBlur(y_channel, (0, 0), sigmaX=6.0)
            y_channel = cv2.addWeighted(
                y_channel,
                1.0 + (self.clarity * 0.45),
                broad_blur,
                -(self.clarity * 0.45),
                0.0,
            )

        if self.amount > 0.0:
            fine_blur = cv2.GaussianBlur(y_channel, (0, 0), sigmaX=self.radius)
            y_channel = cv2.addWeighted(
                y_channel,
                1.0 + self.amount,
                fine_blur,
                -self.amount,
                0.0,
            )

        ycrcb[:, :, 0] = y_channel
        return cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2BGR)

    def parameter_specs(self) -> tuple[FilterParameterSpec, ...]:
        return self._SPECS

    def get_parameter(self, key: str) -> float:
        if key == "amount":
            return self.amount
        if key == "radius":
            return self.radius
        if key == "clarity":
            return self.clarity
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def set_parameter(self, key: str, value: float) -> None:
        if key == "amount":
            self.amount = _clamp(value, 0.0, 2.5)
            return
        if key == "radius":
            self.radius = _clamp(value, 0.5, 3.0)
            return
        if key == "clarity":
            self.clarity = _clamp(value, 0.0, 1.5)
            return
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "amount": self.amount,
            "radius": self.radius,
            "clarity": self.clarity,
        }

    def from_dict(self, data: dict[str, Any]) -> None:
        self.enabled = bool(data.get("enabled", False))
        self.amount = _clamp(float(data.get("amount", 0.8)), 0.0, 2.5)
        self.radius = _clamp(float(data.get("radius", 1.0)), 0.5, 3.0)
        self.clarity = _clamp(float(data.get("clarity", 0.25)), 0.0, 1.5)
