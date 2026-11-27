@echo off
setlocal

echo ============================================
echo  WebcamPro - Build Windows (.exe --onedir)
echo ============================================

set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    echo [ERRO] Ambiente virtual .venv nao encontrado.
    exit /b 1
)

echo [1/3] Limpando builds anteriores...
if exist build rmdir /s /q build
if exist dist\WebcamPro rmdir /s /q dist\WebcamPro
if exist WebcamPro.spec del /q WebcamPro.spec

echo [2/3] Empacotando com PyInstaller (--onedir --noconsole)...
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

echo [3/3] Copiando presets padrao para dist\WebcamPro\presets...
if not exist "dist\WebcamPro\presets" mkdir "dist\WebcamPro\presets"
copy /Y "presets\*.json" "dist\WebcamPro\presets\" >nul

echo.
echo [OK] Build concluido com sucesso!
echo Executavel: dist\WebcamPro\WebcamPro.exe
endlocal
