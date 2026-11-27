---
name: clean-code-python
description: >-
  Use this skill when writing or refactoring Python, OpenCV, and NumPy code in
  WebcamPro to enforce strict type hints, dataclasses, domain exceptions,
  single-responsibility functions, and vectorized frame operations.
---

# Skill: Clean Code em Python

## Tipagem e Contratos
- Use **Type Hints** obrigatórios em todos os parâmetros e retornos de função (ex: `def apply(self, frame: np.ndarray) -> np.ndarray:`).
- Use `@dataclass` para configurações de câmera, parâmetros de recorte (`CropConfig`) e estrutura de presets. Nunca passe dicionários soltos (`dict`) entre módulos quando um objeto tipado for mais claro.

## Legibilidade e Responsabilidade Única
- Funções curtas (idealmente até 25–30 linhas) fazendo apenas uma coisa.
- Nomes explícitos em inglês para código (`frame_bgr`, `target_fps`, `is_virtual_cam_active`).
- Zero comentários óbvios. Comente apenas o **porquê** de decisões técnicas (ex: por que forçar `MJPG` no Windows ou por que usar `INTER_LANCZOS4`).

## Tratamento de Erros
- Nunca use `except Exception: pass`.
- Crie exceções de domínio claras em `core/exceptions.py` (ex: `CameraNotFoundError`, `VirtualCamDriverError`, `InvalidPresetError`) para que a UI possa exibir mensagens amigáveis ao usuário.

## Performance OpenCV / NumPy
- Prefira operações vetorizadas do NumPy/OpenCV; nunca faça loops `for` pixel a pixel em Python.
- Evite cópias desnecessárias de frames (`.copy()`) dentro do loop de vídeo.
