"""Ordered filter processing pipeline with per-stage timing."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from core.filters import (
    BrightnessContrastFilter,
    ClaheFilter,
    DenoiseFilter,
    Filter,
    SaturationFilter,
    SharpenFilter,
    WhiteBalanceFilter,
)


@dataclass(frozen=True)
class FilterTiming:
    """Measured execution time for a single pipeline stage."""

    name: str
    display_name: str
    enabled: bool
    elapsed_ms: float


@dataclass(frozen=True)
class PipelineResult:
    """Output BGR frame together with per-filter timing measurements."""

    frame_bgr: np.ndarray
    timings: tuple[FilterTiming, ...]
    total_ms: float


def convert_bgr_to_rgb(frame_bgr: np.ndarray) -> np.ndarray:
    """Convert a BGR frame to RGB once at the end of core processing."""
    return cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)


class FilterPipeline:
    """Executes filters in fixed order: denoise -> exposure/color -> sharpen."""

    def __init__(self, filters: list[Filter]) -> None:
        self._filters: list[Filter] = list(filters)
        self._filters_by_name: dict[str, Filter] = {f.name: f for f in self._filters}
        self._lock = threading.Lock()
        self._bypass = False

    @classmethod
    def create_default(cls) -> FilterPipeline:
        """Build the standard WebcamPro pipeline in fixed processing order."""
        # Fixed order: denoise -> exposure/color -> sharpen.
        return cls(
            [
                DenoiseFilter(),
                BrightnessContrastFilter(),
                WhiteBalanceFilter(),
                SaturationFilter(),
                ClaheFilter(),
                SharpenFilter(),
            ]
        )

    @property
    def filters(self) -> tuple[Filter, ...]:
        """Return the ordered filters registered in this pipeline."""
        return tuple(self._filters)

    def set_bypass(self, bypass: bool) -> None:
        """Enable or disable full pipeline bypass (for before/after comparison)."""
        with self._lock:
            self._bypass = bypass

    def set_filter_enabled(self, filter_name: str, enabled: bool) -> None:
        """Thread-safely toggle a filter on or off."""
        with self._lock:
            self._get_filter(filter_name).enabled = enabled

    def set_filter_parameter(self, filter_name: str, key: str, value: float) -> None:
        """Thread-safely update a numeric parameter on a filter."""
        with self._lock:
            self._get_filter(filter_name).set_parameter(key, value)

    def to_dict(self) -> dict[str, dict[str, Any]]:
        """Serialize all registered filters in a thread-safe snapshot."""
        with self._lock:
            return {flt.name: flt.to_dict() for flt in self._filters}

    def apply_dict(self, filters_data: dict[str, dict[str, Any]]) -> None:
        """Restore filter states from a preset dictionary (missing filters reset to defaults)."""
        with self._lock:
            for flt in self._filters:
                raw = filters_data.get(flt.name, {})
                flt.from_dict(raw if isinstance(raw, dict) else {})

    def process_bgr(self, frame_bgr: np.ndarray) -> PipelineResult:
        """Run enabled filters in BGR space and return the processed BGR frame with timings."""
        with self._lock:
            bypass = self._bypass

        if bypass:
            timings = tuple(
                FilterTiming(f.name, f.display_name, False, 0.0)
                for f in self._filters
            )
            return PipelineResult(frame_bgr=frame_bgr, timings=timings, total_ms=0.0)

        current = frame_bgr
        stage_timings: list[FilterTiming] = []
        total_ms = 0.0

        for flt in self._filters:
            current, timing = self._run_stage(flt, current)
            stage_timings.append(timing)
            total_ms += timing.elapsed_ms

        return PipelineResult(
            frame_bgr=current,
            timings=tuple(stage_timings),
            total_ms=total_ms,
        )

    def _run_stage(
        self,
        flt: Filter,
        frame_bgr: np.ndarray,
    ) -> tuple[np.ndarray, FilterTiming]:
        """Execute a single filter stage under lock and record its duration."""
        with self._lock:
            if not flt.enabled:
                return frame_bgr, FilterTiming(flt.name, flt.display_name, False, 0.0)

            start = time.perf_counter()
            output = flt.apply(frame_bgr)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return output, FilterTiming(flt.name, flt.display_name, True, elapsed_ms)

    def _get_filter(self, filter_name: str) -> Filter:
        if filter_name not in self._filters_by_name:
            raise KeyError(f"Filter '{filter_name}' is not registered in pipeline.")
        return self._filters_by_name[filter_name]
