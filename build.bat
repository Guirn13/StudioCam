@echo off
setlocal

echo ============================================
echo  WebcamPro - Build Windows (.exe + ZIP)
echo ============================================

set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    echo [ERRO] Ambiente virtual .venv nao encontrado.
    exit /b 1
)

echo [1/4] Limpando builds anteriores...
if exist build rmdir /s /q build
if exist dist\WebcamPro rmdir /s /q dist\WebcamPro
if exist dist\WebcamPro-Windows.zip del /q dist\WebcamPro-Windows.zip
if exist dist\WebcamPro-Setup.exe del /q dist\WebcamPro-Setup.exe
if exist WebcamPro.spec del /q WebcamPro.spec

echo [2/4] Empacotando com PyInstaller (--onedir --noconsole + MediaPipe)...
"%PYTHON_EXE%" -m PyInstaller ^
    --noconsole ^
    --onedir ^
    --clean ^
    --noconfirm ^
    --name WebcamPro ^
    --icon "assets\icon.ico" ^
    --add-data "assets;assets" ^
    --add-data "presets;presets" ^
    --add-data "models;models" ^
    --collect-all pyvirtualcam ^
    --collect-all mediapipe ^
    --collect-all onnxruntime ^
    --exclude-module PySide6.QtWebEngineCore ^
    --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.QtWebEngineQuick ^
    --exclude-module PySide6.QtPdf ^
    --exclude-module PySide6.QtPdfWidgets ^
    main.py

if errorlevel 1 (
    echo [ERRO] Falha no build do PyInstaller.
    exit /b 1
)

echo [3/4] Copiando assets, presets, modelos e LEIA-ME.txt para dist\WebcamPro...
if not exist "dist\WebcamPro\assets" mkdir "dist\WebcamPro\assets"
if not exist "dist\WebcamPro\presets" mkdir "dist\WebcamPro\presets"
if not exist "dist\WebcamPro\models" mkdir "dist\WebcamPro\models"
copy /Y "assets\icon.ico" "dist\WebcamPro\assets\" >nul
copy /Y "assets\icon.png" "dist\WebcamPro\assets\" >nul
copy /Y "presets\*.json" "dist\WebcamPro\presets\" >nul
copy /Y "models\*.tflite" "dist\WebcamPro\models\" >nul
copy /Y "models\*.onnx" "dist\WebcamPro\models\" >nul
copy /Y "LEIA-ME.txt" "dist\WebcamPro\LEIA-ME.txt" >nul

echo [4/4] Gerando pacote portatil dist\WebcamPro-Windows.zip...
"%PYTHON_EXE%" -c "import zipfile; from pathlib import Path; src = Path('dist/WebcamPro'); dst = Path('dist/WebcamPro-Windows.zip'); z = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED, compresslevel=6); [z.write(p, Path('WebcamPro') / p.relative_to(src)) for p in src.rglob('*') if p.is_file()]; z.close()"
if errorlevel 1 (
    echo [ERRO] Falha ao gerar WebcamPro-Windows.zip.
    exit /b 1)

echo.
echo [OK] Build concluido com sucesso!
echo Executavel local: dist\WebcamPro\WebcamPro.exe
echo Pacote para enviar: dist\WebcamPro-Windows.zip
endlocal
