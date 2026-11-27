---
name: clean-architecture-desktop
description: >-
  Use this skill when designing, creating, or modifying modules in WebcamPro to
  enforce Clean Architecture boundaries between core/ and ui/, mandatory directory
  structure, and QThread/OpenCV video pipeline data flow rules.
---

# Skill: Clean Architecture para App Desktop (WebcamPro)

## Regra de Ouro (Fronteira `core/` vs `ui/`)
- A pasta `core/` é o "backend" da aplicação. **Nenhum arquivo em `core/` pode importar `PySide6` ou qualquer biblioteca de interface.**
- Toda lógica de captura, pipeline de filtros, recorte, saída para câmera virtual e persistência de presets deve funcionar em Python puro + OpenCV + NumPy.
- A pasta `ui/` é apenas uma camada fina de apresentação: ela lê inputs do usuário (sliders, combos, botões), chama o `core/` e desenha frames.

## Estrutura de Pastas Obrigatória
- `main.py`: Ponto de entrada. Faz a injeção de dependências (instancia serviços do `core/` e passa para a `ui/`).
- `core/`: Lógica de negócio pura (`capture.py`, `filters.py`, `pipeline.py`, `crop.py`, `output.py`, `presets_repo.py`).
- `ui/`: Janelas, painéis, workers Qt (`QThread`) que encapsulam chamadas do `core/`.
- `presets/`: Arquivos JSON de configuração.

## Regras de Threading e Fluxo de Dados
- Nunca execute captura ou processamento OpenCV na thread principal da UI.
- O worker (`QThread`) fica na camada de integração/UI e apenas orquestra as classes puras do `core/`.
- Se o processamento atrasar em relação à câmera, descarte o frame antigo (nunca deixe a fila crescer).
- Converta BGR → RGB uma única vez no final do pipeline antes de enviar para o preview Qt e para o `pyvirtualcam`.
