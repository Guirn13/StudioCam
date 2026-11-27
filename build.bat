@echo off
setlocal

echo ============================================
echo  WebcamPro - Build Windows (.exe + Setup)
echo ============================================

set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    echo [ERRO] Ambiente virtual .venv nao encontrado.
    exit /b 1
)

echo [1/4] Limpando builds anteriores...
if exist build rmdir /s /q build
if exist dist\WebcamPro rmdir /s /q dist\WebcamPro
if exist dist\WebcamPro-Setup.exe del /q dist\WebcamPro-Setup.exe
if exist WebcamPro.spec del /q WebcamPro.spec

echo [2/4] Empacotando com PyInstaller (--onedir --noconsole)...
"%PYTHON_EXE%" -m PyInstaller ^
    --noconsole ^
    --onedir ^
    --clean ^
    --noconfirm ^
    --name WebcamPro ^
    --add-data "presets;presets" ^
    --collect-all pyvirtualcam ^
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

echo [3/4] Copiando presets padrao para dist\WebcamPro\presets...
if not exist "dist\WebcamPro\presets" mkdir "dist\WebcamPro\presets"
copy /Y "presets\*.json" "dist\WebcamPro\presets\" >nul

echo [4/4] Gerando instalador unico com Inno Setup (se disponivel)...
set "ISCC_EXE="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC_EXE=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"

if defined ISCC_EXE (
    "%ISCC_EXE%" installer.iss
    if errorlevel 1 (
        echo [ERRO] Falha ao compilar installer.iss.
        exit /b 1
    )
    echo.
    echo [OK] Build e instalador concluidos com sucesso!
    echo Instalador unico: dist\WebcamPro-Setup.exe
) else (
    echo [AVISO] Inno Setup 6 nao encontrado; pulando geracao do instalador.
    echo [OK] Executavel gerado em: dist\WebcamPro\WebcamPro.exe
)
endlocal
