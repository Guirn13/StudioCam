from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np

from core.exceptions import ModelLoadError
from core.filters import Filter, FilterParameterSpec
from core.math_utils import clamp, make_even

DEFAULT_AI_MODEL_FILENAME = "realesr-animevideov3.onnx"
MIN_AI_WIDTH = 160.0
MAX_AI_WIDTH = 384.0
DEFAULT_AI_WIDTH = 192.0
AI_WIDTH_STEP = 32.0
DEFAULT_STRENGTH = 75.0


class AiEnhanceFilter(Filter):
    _SPECS: tuple[FilterParameterSpec, ...] = (
        FilterParameterSpec("strength", "Intensidade IA", 0.0, 100.0, 5.0, DEFAULT_STRENGTH, "%"),
        FilterParameterSpec(
            "ai_width",
            "Resolução IA (px)",
            MIN_AI_WIDTH,
            MAX_AI_WIDTH,
            AI_WIDTH_STEP,
            DEFAULT_AI_WIDTH,
            " px",
        ),
    )

    def __init__(
        self,
        model_path: Path,
        enabled: bool = False,
        strength: float = DEFAULT_STRENGTH,
        ai_width: float = DEFAULT_AI_WIDTH,
    ) -> None:
        super().__init__(
            name="ai_enhance",
            display_name="IA Super-Resolução (GPU)",
            enabled=enabled,
        )
        self._model_path = model_path
        self.strength: float = clamp(strength, 0.0, 100.0)
        self.ai_width: int = self._normalize_width(ai_width)
        self._session: Any | None = None
        self._input_name: str = ""
        self._output_name: str = ""
        self._active_provider: str = "inactive"

    @property
    def active_provider(self) -> str:
        return self._active_provider

    def apply(self, frame_bgr: np.ndarray) -> np.ndarray:
        if self.strength <= 0.0:
            return frame_bgr

        self._ensure_session()
        orig_h, orig_w = frame_bgr.shape[:2]
        in_w, in_h = self._compute_input_size(orig_w, orig_h)

        tensor = self._preprocess(frame_bgr, in_w, in_h)
        raw_output = self._session.run([self._output_name], {self._input_name: tensor})[0][0]
        enhanced_bgr = self._postprocess(raw_output, orig_w, orig_h)

        if self.strength >= 100.0:
            return enhanced_bgr
        alpha = self.strength / 100.0
        return cv2.addWeighted(enhanced_bgr, alpha, frame_bgr, 1.0 - alpha, 0.0)

    def close(self) -> None:
        self._session = None
        self._input_name = ""
        self._output_name = ""
        self._active_provider = "inactive"

    def parameter_specs(self) -> tuple[FilterParameterSpec, ...]:
        return self._SPECS

    def get_parameter(self, key: str) -> float:
        if key == "strength":
            return self.strength
        if key == "ai_width":
            return float(self.ai_width)
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def set_parameter(self, key: str, value: float) -> None:
        if key == "strength":
            self.strength = clamp(value, 0.0, 100.0)
            return
        if key == "ai_width":
            self.ai_width = self._normalize_width(value)
            return
        raise KeyError(f"Unknown parameter '{key}' for {self.name}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "strength": self.strength,
            "ai_width": float(self.ai_width),
        }

    def from_dict(self, data: dict[str, Any]) -> None:
        self.enabled = bool(data.get("enabled", False))
        self.strength = clamp(float(data.get("strength", DEFAULT_STRENGTH)), 0.0, 100.0)
        self.ai_width = self._normalize_width(float(data.get("ai_width", DEFAULT_AI_WIDTH)))

    def _ensure_session(self) -> None:
        if self._session is not None:
            return
        if not self._model_path.is_file():
            raise ModelLoadError(
                f"Modelo de IA Super-Resolução não encontrado: '{self._model_path}'."
            )
        session = self._create_onnx_session()
        self._session = session
        self._input_name = session.get_inputs()[0].name
        self._output_name = session.get_outputs()[0].name
        active = session.get_providers()
        self._active_provider = active[0] if active else "CPUExecutionProvider"

    def _create_onnx_session(self) -> Any:
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise ModelLoadError(
                "Pacote 'onnxruntime-directml' não instalado. Execute: pip install onnxruntime-directml"
            ) from exc

        try:
            options = ort.SessionOptions()
            options.enable_mem_pattern = False
            options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

            available = ort.get_available_providers()
            preferred = [
                p for p in ("DmlExecutionProvider", "CPUExecutionProvider") if p in available
            ]
            return ort.InferenceSession(
                str(self._model_path),
                sess_options=options,
                providers=preferred or ["CPUExecutionProvider"],
            )
        except Exception as exc:
            raise ModelLoadError(
                f"Falha ao inicializar modelo de IA Super-Resolução '{self._model_path.name}': {exc}"
            ) from exc

    def _compute_input_size(self, orig_w: int, orig_h: int) -> tuple[int, int]:
        target_w = min(orig_w, self.ai_width)
        scale = target_w / float(orig_w)
        target_h = max(32, int(round(orig_h * scale)))
        return max(32, make_even(target_w)), max(32, make_even(target_h))

    @staticmethod
    def _preprocess(frame_bgr: np.ndarray, in_w: int, in_h: int) -> np.ndarray:
        small_bgr = cv2.resize(frame_bgr, (in_w, in_h), interpolation=cv2.INTER_LINEAR)
        return cv2.dnn.blobFromImage(
            small_bgr,
            scalefactor=1.0 / 255.0,
            swapRB=True,
            crop=False,
        )

    @staticmethod
    def _postprocess(output_chw: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
        np.maximum(output_chw, 0.0, out=output_chw)
        r_u8 = cv2.convertScaleAbs(output_chw[0], alpha=255.0)
        g_u8 = cv2.convertScaleAbs(output_chw[1], alpha=255.0)
        b_u8 = cv2.convertScaleAbs(output_chw[2], alpha=255.0)
        out_bgr = cv2.merge((b_u8, g_u8, r_u8))
        out_h, out_w = out_bgr.shape[:2]
        if out_w == target_w and out_h == target_h:
            return out_bgr
        interp = cv2.INTER_AREA if out_w > target_w else cv2.INTER_LINEAR
        return cv2.resize(out_bgr, (target_w, target_h), interpolation=interp)

    @staticmethod
    def _normalize_width(value: float) -> int:
        clamped = clamp(value, MIN_AI_WIDTH, MAX_AI_WIDTH)
        snapped = round((clamped - MIN_AI_WIDTH) / AI_WIDTH_STEP) * AI_WIDTH_STEP + MIN_AI_WIDTH
        return int(clamp(snapped, MIN_AI_WIDTH, MAX_AI_WIDTH))
