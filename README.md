# WebcamPro

Aplicativo desktop para Windows de aprimoramento de webcam em tempo real com saída para câmera virtual (OBS Virtual Camera), construído em Python com **PySide6**, **OpenCV**, **MediaPipe** e **ONNX Runtime (DirectML)**.

## Funcionalidades

- **Pipeline de Filtros em Tempo Real** (ordem fixa `denoise → IA → exposição/cor → nitidez`):
  - Redução de Ruído (Bilateral)
  - IA Super-Resolução via GPU (`realesr-animevideov3.onnx` com ONNX Runtime DirectML)
  - Brilho e Contraste
  - Balanço de Branco (Temperatura e Matiz via LUT)
  - Saturação (HSV via LUT)
  - CLAHE (Contraste Local em LAB)
  - Nitidez & Clareza (Unsharp Mask apenas no canal de luminância Y)
- **Fundo Virtual (MediaPipe Selfie Segmenter):** desfoque suave em tempo real ou substituição por imagem personalizada com suavização temporal e controle de recorte de bordas.
- **Recorte, Resolução e Auto-Framing:** proporções `16:9`, `4:3`, `1:1`, `9:16` (`720p`/`1080p`), modo **Personalizada** com controle independente de **Largura** e **Altura** em pixels, zoom/pan e acompanhamento automático de rosto (MediaPipe FaceDetector).
- **Câmera Virtual:** saída direta via `pyvirtualcam` (compatível com Zoom, Teams, Meet, Discord, OBS).
- **Presets em JSON:** salvar, renomear, excluir, importar e exportar configurações completas (filtros, recorte e fundo), além de presets padrão (`Reunião`, `Live`, `Pouca luz`).
- **Comparação Antes/Depois:** botão de pressão contínua para visualizar o sinal original da câmera sem processamento.

## Arquitetura

O projeto segue **Clean Architecture** separando completamente o domínio (`core/`) da camada de apresentação (`ui/`):

```text
webcam-pro/
├── main.py                 # Ponto de entrada e injeção de dependências
├── core/                   # Lógica pura (Python + OpenCV + NumPy, sem PySide6)
│   ├── ai_upscaler.py      # Filtro de Super-Resolução ONNX/DirectML (Strategy)
│   ├── background.py       # Segmentação e composição de fundo (Adapter)
│   ├── capture.py          # Captura de câmera Windows DSHOW/MSMF (Adapter)
│   ├── crop.py             # Recorte, resolução personalizada e redimensionamento
│   ├── exceptions.py       # Exceções de domínio
│   ├── face_tracker.py     # Rastreamento facial suave (Adapter)
│   ├── filters.py          # Interface Filter(ABC) e filtros OpenCV (Strategy)
│   ├── math_utils.py       # Funções auxiliares de clamping e paridade
│   ├── output.py           # Saída pyvirtualcam thread-safe (Adapter)
│   ├── pipeline.py         # FilterPipeline com medição de tempo por etapa
│   └── presets_repo.py     # Persistência e validação de presets JSON (Repository)
├── ui/                     # Camada de apresentação PySide6
│   ├── capture_worker.py   # QThread de captura/processamento com descarte de frames atrasados
│   ├── controls_panel.py   # Painel lateral de presets, filtros, fundo e recorte
│   ├── fluid_widgets.py    # Controles animados com física de mola
│   ├── main_window.py      # Janela principal e integração com o core
│   ├── preview_widget.py   # Preview de vídeo com HUD flutuante
│   └── theme.py            # Tokens de design e stylesheet escuro
├── models/                 # Modelos locais (.tflite e .onnx)
├── presets/                # Presets JSON salvos
├── assets/                 # Ícones da aplicação
├── build.bat               # Script de empacotamento Windows (.exe + .zip)
└── installer.iss           # Script Inno Setup para instalador Windows
```

## Como Executar (Desenvolvimento)

### Pré-requisitos
- Windows 10/11
- Python 3.12
- [OBS Studio](https://obsproject.com/) instalado (execute "Iniciar Câmera Virtual" ao menos uma vez para registrar o driver no Windows)

### Instalação e Execução

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## Gerar Executável Windows (`.exe` + `.zip`)

```powershell
.\build.bat
```

O executável será gerado em `dist\WebcamPro\WebcamPro.exe` e o pacote portátil em `dist\WebcamPro-Windows.zip`.
