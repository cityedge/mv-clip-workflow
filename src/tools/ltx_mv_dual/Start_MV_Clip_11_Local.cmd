@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "MV_PY=%~dp0.venv\Scripts\python.exe"
if not exist "%MV_PY%" if exist "%~dp0python_path.txt" set /p "MV_PY=" < "%~dp0python_path.txt"
if defined LTX_LOCAL_PYTHON set "MV_PY=%LTX_LOCAL_PYTHON%"
if not exist "%MV_PY%" (
  echo Python が見つかりません。README_JA_EN.md の手順で .venv を作成してください。
  echo Python not found. See README_JA_EN.md for .venv or python_path.txt.
  pause
  exit /b 1
)
if /i "%~1"=="--setup" goto setup
if exist "%~dp0ffmpeg\bin\ffmpeg.exe" set "PATH=%~dp0ffmpeg\bin;%PATH%"
"%MV_PY%" -X utf8 -B "%~dp0app.py" %*
set "MV_EXIT=%ERRORLEVEL%"
if not "%MV_EXIT%"=="0" pause
exit /b %MV_EXIT%

:setup
"%MV_PY%" -X utf8 -B "%~dp0setup_packages.py" %*
exit /b %ERRORLEVEL%
