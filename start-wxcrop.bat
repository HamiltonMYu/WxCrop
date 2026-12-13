@echo off
rem WxCrop on your own computer, one step: double-click this file.
rem It sets everything up on the first run, starts the local page and opens it in the browser.
rem Python 3.11 or newer is used if it is installed. Otherwise a private copy is fetched into the folder .uv
rem (nothing outside this folder is touched). The chat needs the Codex CLI signed in with ChatGPT:
rem this script offers to install it and to sign in.
setlocal
cd /d "%~dp0"
title WxCrop

set "PY="
call :try py -3.13
if not defined PY call :try py -3.12
if not defined PY call :try py -3.11
if not defined PY call :try py -3
if not defined PY call :try python
if not defined PY call :try python3

if not exist ".venv\Scripts\python.exe" goto :makevenv
".venv\Scripts\python.exe" -c "import sys" >nul 2>nul
if not errorlevel 1 goto :packages
rmdir /s /q ".venv"

:makevenv
echo First run: creating the Python environment in .venv ...
if not defined PY goto :privatepython
%PY% -m venv .venv >nul 2>nul
if not errorlevel 1 goto :packages

:privatepython
set "UVEXE=%~dp0.uv\uv.exe"
set "UV_UNMANAGED_INSTALL=%~dp0.uv"
set "UV_PYTHON_INSTALL_DIR=%~dp0.uv\python"
if exist "%UVEXE%" goto :uvvenv
echo Setting up a private copy of Python inside this folder (about 50 MB, once) ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" >nul 2>nul
if not exist "%UVEXE%" goto :nopython

:uvvenv
if exist ".venv" rmdir /s /q ".venv"
"%UVEXE%" venv --seed --python 3.12 .venv
if errorlevel 1 goto :nopython

:packages
fc /b requirements-local.txt ".venv\wxcrop-requirements.txt" >nul 2>nul
if not errorlevel 1 goto :codex
echo Installing the Python packages. This takes several minutes the first time ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>nul
".venv\Scripts\python.exe" -m pip install -r requirements-local.txt
if errorlevel 1 goto :pipfail
copy /y requirements-local.txt ".venv\wxcrop-requirements.txt" >nul

:codex
where codex >nul 2>nul
if not errorlevel 1 goto :login
echo.
echo The chat answers with your own ChatGPT subscription through the Codex CLI, which is not installed yet.
echo Install it now? It starts by itself in 15 seconds. Press N to skip.
choice /c YN /t 15 /d Y /m "Install"
if errorlevel 2 goto :nocodex
rem CODEX_NON_INTERACTIVE=1 stops the installer from asking to launch Codex, which would take over this window.
set "CODEX_NON_INTERACTIVE=1"
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://chatgpt.com/codex/install.ps1 | iex"
set "CODEX_NON_INTERACTIVE="
for /f "delims=" %%P in ('powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','User')"') do set "PATH=%PATH%;%%P"
where codex >nul 2>nul
if errorlevel 1 goto :nocodex

:login
call codex login status >nul 2>nul
if not errorlevel 1 goto :run
echo.
echo Sign in with your ChatGPT account in the browser window that opens ...
call codex login
if errorlevel 1 echo The sign-in was not completed. The chat stays off and the maps work. Start WxCrop again to retry.
if not errorlevel 1 echo Signed in. If the page does not open or the chat stays off, close this window and double-click start-wxcrop.bat again.
goto :run

:nocodex
echo Note: the Codex CLI was not found, so the chat is switched off. The maps work without it.
echo       The Connections button on the page shows how to add it.
echo       If you just installed it, close this window and double-click start-wxcrop.bat again.

:run
echo Starting WxCrop. Keep this window open while you use it. Close it to stop.
".venv\Scripts\python.exe" local_app.py --open %*
if errorlevel 131 goto :runfail
if errorlevel 130 goto :done
if errorlevel 1 goto :runfail
goto :done

:nopython
echo.
echo Python could not be set up. Check the internet connection and start WxCrop again.
echo Or install Python 3.11 or newer from https://www.python.org/downloads/ (tick "Add python.exe to PATH") and start WxCrop again.
goto :fail

:pipfail
echo.
echo The Python packages could not be installed. Check the internet connection and start WxCrop again.
goto :fail

:runfail
echo.
echo WxCrop stopped with an error. The messages above say why.
goto :fail

:fail
echo.
pause
exit /b 1

:done
exit /b 0

:try
%* -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=%*"
exit /b 0
