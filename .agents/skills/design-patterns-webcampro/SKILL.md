---
name: design-patterns-webcampro
description: >-
  Use this skill when implementing filters, the video processing pipeline,
  camera capture, virtual camera output, or JSON preset persistence in WebcamPro
  following Strategy, Pipeline, Adapter, and Repository patterns.
---

# Skill: Design Patterns Aplicados (WebcamPro)

Use apenas os padrões abaixo onde eles resolvem um problema real do projeto. Evite over-engineering.

## 1. Strategy (`core/filters.py`)
- Crie uma classe base abstrata `Filter(ABC)` com:
  - `name: str`
  - `enabled: bool`
  - `apply(self, frame: np.ndarray) -> np.ndarray`
  - `to_dict() -> dict` e `from_dict(data: dict)` (para serialização em presets).
- Cada filtro (Brilho/Contraste, Saturação, Balanço de Branco, CLAHE, Nitidez, Denoise) é uma subclasse independente.

## 2. Pipeline / Chain of Responsibility (`core/pipeline.py`)
- A classe `FilterPipeline` mantém uma lista ordenada de filtros.
- A ordem de execução deve ser fixa e explícita: **denoise → exposição/cor → nitidez**.
- O pipeline deve ignorar filtros com `enabled=False` e medir o tempo de execução (ms) de cada etapa sem poluir a lógica interna dos filtros.

## 3. Adapter (`core/capture.py` e `core/output.py`)
- Encapsule `cv2.VideoCapture` em uma classe `CameraCapture` para isolar detalhes do Windows (`CAP_DSHOW`/`CAP_MSMF`, `MJPG`, resolução, FPS).
- Encapsule `pyvirtualcam.Camera` em uma classe `VirtualCameraOutput` para isolar erros de driver do OBS e permitir testes sem driver instalado.

## 4. Repository (`core/presets_repo.py`)
- Centralize toda leitura, escrita, validação, importação e exportação de presets JSON em um `PresetRepository`.
- A UI nunca deve abrir arquivos `.json` diretamente com `open()`.
