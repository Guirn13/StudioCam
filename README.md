# StudioCam

Aplicativo desktop para Windows de aprimoramento de webcam em tempo real com IA (Super-Resolução via GPU DirectML), fundo virtual, auto-framing e saída para câmera virtual (OBS Virtual Camera).

---

## Problema e Solução

**Problema:** Webcams integradas e modelos intermediários costumam entregar imagem com ruído, baixo contraste e enquadramento estático em reuniões e transmissões ao vivo, enquanto softwares proprietários de correção de vídeo exigem placas específicas ou consomem excessivamente a CPU.

**Solução:** O **StudioCam** oferece um pipeline de processamento de imagem em tempo real leve e modular em Python (**OpenCV**, **MediaPipe** e **ONNX Runtime DirectML**), com interface fluida em **PySide6**, presets salvos em JSON e saída direta via câmera virtual compatível com Zoom, Teams, Google Meet, Discord e OBS.

---

## Stack e Arquitetura

### Tecnologias
- **Linguagem:** Python 3.12
- **Interface Desktop:** PySide6 (Qt6) com tema escuro e controles animados
- **Processamento de Vídeo & IA:** OpenCV, NumPy, MediaPipe (Selfie Segmenter + FaceDetector), ONNX Runtime DirectML (`realesr-animevideov3.onnx`)
- **Câmera Virtual & Empacotamento:** `pyvirtualcam` (OBS Virtual Camera), PyInstaller e Inno Setup

### Clean Architecture
O projeto separa completamente o domínio de processamento de vídeo (`core/`) da camada de apresentação (`ui/`), permitindo testar as regras de negócio de forma isolada sem depender de câmera física ou interface gráfica:

```text
StudioCam/
├── main.py                 # Ponto de entrada e injeção de dependências
├── core/                   # Domínio puro (Python + OpenCV + NumPy, sem PySide6)
│   ├── ai_upscaler.py      # Super-Resolução ONNX/DirectML (Strategy)
│   ├── background.py       # Segmentação e composição de fundo (Adapter)
│   ├── capture.py          # Captura Windows DSHOW/MSMF (Adapter)
│   ├── crop.py             # Recorte, resolução personalizada e redimensionamento
│   ├── exceptions.py       # Exceções de domínio
│   ├── face_tracker.py     # Rastreamento facial suave (Adapter)
│   ├── filters.py          # Interface Filter(ABC) e filtros OpenCV (Strategy)
│   ├── math_utils.py       # Utilitários matemáticos de clamping e paridade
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
├── tests/                  # Testes unitários do domínio (unittest)
├── models/                 # Modelos locais (.tflite e .onnx)
├── presets/                # Presets JSON padrão e salvos
├── assets/                 # Ícones da aplicação
├── build.bat               # Script de empacotamento Windows (.exe + .zip)
└── installer.iss           # Script Inno Setup para instalador Windows
```

### Fluxo do Pipeline em Tempo Real
`Captura (DSHOW/MSMF)` → `Denoise (Bilateral)` → `IA Super-Resolução (DirectML)` → `Exposição/Cor (LUT + LAB)` → `Nitidez (Unsharp Mask em Y)` → `Fundo Virtual (MediaPipe)` → `Recorte / Auto-Framing` → `Preview Qt + Câmera Virtual`

---

## Funcionalidades

- **Pipeline de Filtros em Tempo Real:** redução de ruído, IA Super-Resolução via GPU, brilho/contraste, balanço de branco (temperatura e matiz via LUT), saturação (HSV via LUT), CLAHE (LAB) e nitidez seletiva no canal de luminância.
- **Fundo Virtual:** desfoque suave em tempo real ou substituição por imagem personalizada com suavização temporal e ajuste de bordas.
- **Recorte, Resolução e Auto-Framing:** proporções `16:9`, `4:3`, `1:1`, `9:16` (`720p`/`1080p`), resolução personalizada, zoom/pan e acompanhamento automático de rosto.
- **Câmera Virtual:** saída direta via `pyvirtualcam` para Zoom, Teams, Meet, Discord e OBS.
- **Presets em JSON:** criar, renomear, excluir, importar e exportar perfis completos (`Reunião`, `Live`, `Pouca luz`).
- **Comparação Antes/Depois:** botão de pressão contínua para comparar o sinal original com o frame processado.

---

## Como Rodar Localmente

### Pré-requisitos
- Windows 10/11
- Python 3.12
- [OBS Studio](https://obsproject.com/) instalado (execute "Iniciar Câmera Virtual" ao menos uma vez para registrar o driver no Windows)

### Instalação e Execução
```powershell
git clone https://github.com/Guirn13/StudioCam.git
cd StudioCam
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

*(O projeto não exige variáveis de ambiente externas para execução local.)*

---

## Testes Automatizados

```powershell
python -m unittest discover -s tests -v
```

---

## Gerar Executável Windows (`.exe` + `.zip`)

```powershell
.\build.bat
```

O executável será gerado em `dist\WebcamPro\WebcamPro.exe` e o pacote portátil em `dist\WebcamPro-Windows.zip`.

---

## Demonstração

> Em breve: comparativo visual Antes/Depois e captura da interface em uso com OBS Virtual Camera.

---

## Autor

**Guilherme Neves** — [GitHub](https://github.com/Guirn13) • [Portfólio](https://guirn.com.br) • [LinkedIn](https://www.linkedin.com/in/guilherme-neves-868090231/)
