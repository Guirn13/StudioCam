from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from core.math_utils import clamp


@dataclass(frozen=True)
class FilterParameterSpec:
    key: str
    label: str
    min_value: float
    max_value: float
    step: float
    default: float
    unit: str = ""


class Filter(ABC):
    name: str
    display_name: str
    enabled: bool

    def __init__(self, name: str, display_name: str, enabled: bool = False) -> None:
        self.name = name
        self.display_name = display_name
        self.enabled = enabled

    def close(self) -> None:
        return

    @abstractmethod
    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        pass

    @abstractmethod
    def parameter_specs(self) -> tuple[FilterParameterSpec, ...]:
        pass

    @abstractmethod
    def get_parameter(self, key: str) -> float:
        pass

    @abstractmethod
    def set_parameter(self, key: str, value: float) -> None:
        pass

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        pass

    @abstractmethod
    def from_dict(self, data: dict[str, Any]) -> None:
        pass


def _build_scale_lut(scale: float) -> np.ndarray:
    values = np.arange(256, dtype=np.float32) * scale
    return np.clip(values, 0.0, 255.0).astype(np.uint8)


class DenoiseFilter(Filter):
    _SPECS: tuple[FilterParameterSpec, ...] = (
        FilterParameterSpec("strength", "Intensidade", 0.0, 100.0, 5.0, 35.0),
    )

    def __init__(self, enabled: bool = False, strength: float = 35.0) -> None:
        super().__init__(name="denoise", display_name="Redução de Ruído", enabled=enabled)
        self.strength: float = clamp(strength, 0.0, 100.0)

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        if self.strength <= 0.0:
            return frame_bgr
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
            self.strength = clamp(value, 0.0, 100.0)
            return
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def to_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "strength": self.strength}

    def from_dict(self, data: dict[str, Any]) -> None:
        self.enabled = bool(data.get("enabled", False))
        self.strength = clamp(float(data.get("strength", 35.0)), 0.0, 100.0)


class BrightnessContrastFilter(Filter):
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
        self.brightness: float = clamp(brightness, -100.0, 100.0)
        self.contrast: float = clamp(contrast, 0.5, 2.0)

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
            self.brightness = clamp(value, -100.0, 100.0)
            return
        if key == "contrast":
            self.contrast = clamp(value, 0.5, 2.0)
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
        self.brightness = clamp(float(data.get("brightness", 0.0)), -100.0, 100.0)
        self.contrast = clamp(float(data.get("contrast", 1.0)), 0.5, 2.0)


class WhiteBalanceFilter(Filter):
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
        self.temperature: float = clamp(temperature, -50.0, 50.0)
        self.tint: float = clamp(tint, -50.0, 50.0)
        self._lut_cache_key: tuple[float, float] | None = None
        self._lut_bgr: np.ndarray | None = None

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        if self.temperature == 0.0 and self.tint == 0.0:
            return frame_bgr
        return cv2.LUT(frame_bgr, self._get_lut())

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
            self.temperature = clamp(value, -50.0, 50.0)
            return
        if key == "tint":
            self.tint = clamp(value, -50.0, 50.0)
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
        self.temperature = clamp(float(data.get("temperature", 0.0)), -50.0, 50.0)
        self.tint = clamp(float(data.get("tint", 0.0)), -50.0, 50.0)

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
    _SPECS: tuple[FilterParameterSpec, ...] = (
        FilterParameterSpec("saturation", "Saturação", 0.0, 2.0, 0.05, 1.0, "x"),
    )

    def __init__(self, enabled: bool = False, saturation: float = 1.0) -> None:
        super().__init__(name="saturation", display_name="Saturação", enabled=enabled)
        self.saturation: float = clamp(saturation, 0.0, 2.0)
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
            self.saturation = clamp(value, 0.0, 2.0)
            return
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def to_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "saturation": self.saturation}

    def from_dict(self, data: dict[str, Any]) -> None:
        self.enabled = bool(data.get("enabled", False))
        self.saturation = clamp(float(data.get("saturation", 1.0)), 0.0, 2.0)

    def _get_lut(self) -> np.ndarray:
        if self._lut is None or self._cached_value != self.saturation:
            self._lut = _build_scale_lut(self.saturation)
            self._cached_value = self.saturation
        return self._lut


class ClaheFilter(Filter):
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
        self.clip_limit: float = clamp(clip_limit, 0.5, 6.0)
        self.tile_size: int = int(clamp(tile_size, 4.0, 16.0))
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
            self.clip_limit = clamp(value, 0.5, 6.0)
            return
        if key == "tile_size":
            self.tile_size = int(clamp(value, 4.0, 16.0))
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
        self.clip_limit = clamp(float(data.get("clip_limit", 2.0)), 0.5, 6.0)
        self.tile_size = int(clamp(float(data.get("tile_size", 8.0)), 4.0, 16.0))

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
        self.amount: float = clamp(amount, 0.0, 2.5)
        self.radius: float = clamp(radius, 0.5, 3.0)
        self.clarity: float = clamp(clarity, 0.0, 1.5)

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        if self.amount <= 0.0 and self.clarity <= 0.0:
            return frame_bgr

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
            self.amount = clamp(value, 0.0, 2.5)
            return
        if key == "radius":
            self.radius = clamp(value, 0.5, 3.0)
            return
        if key == "clarity":
            self.clarity = clamp(value, 0.0, 1.5)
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
        self.amount = clamp(float(data.get("amount", 0.8)), 0.0, 2.5)
        self.radius = clamp(float(data.get("radius", 1.0)), 0.5, 3.0)
        self.clarity = clamp(float(data.get("clarity", 0.25)), 0.0, 1.5)
