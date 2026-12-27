@echo off
setlocal

if "%~1"=="" (
    echo Usage: core\new_project.bat ^<project_name^>
    exit /b 1
)

set "ROOT_DIR=%~dp0.."
set "TEMPLATE_DIR=%ROOT_DIR%\projects\_template"
set "TARGET_DIR=%ROOT_DIR%\projects\%~1"

if not exist "%TEMPLATE_DIR%" (
    echo [ERROR] Template directory not found: %TEMPLATE_DIR%
    exit /b 1
)

if exist "%TARGET_DIR%" (
    echo [ERROR] Project already exists: %TARGET_DIR%
    exit /b 1
)

xcopy "%TEMPLATE_DIR%" "%TARGET_DIR%\" /E /I /Q /Y >nul
if errorlevel 1 (
    echo [ERROR] Failed to copy template to %TARGET_DIR%
    exit /b 1
)

if not exist "%TARGET_DIR%\specs\baselines" mkdir "%TARGET_DIR%\specs\baselines"
if not exist "%TARGET_DIR%\reports" mkdir "%TARGET_DIR%\reports"
if not exist "%TARGET_DIR%\tests\web\pages" mkdir "%TARGET_DIR%\tests\web\pages"
if not exist "%TARGET_DIR%\tests\mobile\pages" mkdir "%TARGET_DIR%\tests\mobile\pages"
if not exist "%TARGET_DIR%\tests\api" mkdir "%TARGET_DIR%\tests\api"

echo Created Validation Box project: %TARGET_DIR%
endlocal
