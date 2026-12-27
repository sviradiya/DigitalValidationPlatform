@echo off
setlocal

set "ROOT_DIR=%~dp0.."
set "BASE_DIR=%ROOT_DIR%\.."
if not exist "%BASE_DIR%\tools\.venv\Scripts\python.exe" (
    if exist "%ROOT_DIR%\..\..\tools\.venv\Scripts\python.exe" (
        set "BASE_DIR=%ROOT_DIR%\..\.."
    ) else (
        set "BASE_DIR=C:\Users\siddhi.viradiya\Installation"
    )
)
set "PYTHON_EXE=%BASE_DIR%\tools\.venv\Scripts\python.exe"
set "PLAYWRIGHT_BROWSERS_PATH=%BASE_DIR%\browsers"

if not exist "%PYTHON_EXE%" (
    echo [ERROR] Portable python not found: %PYTHON_EXE%
    exit /b 1
)

"%PYTHON_EXE%" "%ROOT_DIR%\core\orchestrator.py" %*
exit /b %ERRORLEVEL%
