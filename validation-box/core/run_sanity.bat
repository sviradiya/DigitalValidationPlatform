@echo off
setlocal

if "%~1"=="" (
    echo Usage: core\run_sanity.bat ^<project_name^>
    exit /b 1
)

set "ROOT_DIR=%~dp0.."
set "BASE_DIR=%ROOT_DIR%\.."
set "PROJECT_DIR=%ROOT_DIR%\projects\%~1"
set "PYTEST_EXE=%BASE_DIR%\tools\.venv\Scripts\pytest.exe"
set "PLAYWRIGHT_BROWSERS_PATH=%BASE_DIR%\browsers"

if not exist "%PROJECT_DIR%\tests\ui" (
    echo [ERROR] Project UI test directory not found: %PROJECT_DIR%\tests\ui
    exit /b 1
)

if not exist "%PYTEST_EXE%" (
    echo [ERROR] Portable pytest not found: %PYTEST_EXE%
    exit /b 1
)

if not exist "%PROJECT_DIR%\reports" mkdir "%PROJECT_DIR%\reports"

"%PYTEST_EXE%" -c "%PROJECT_DIR%\pytest.ini" "%PROJECT_DIR%\tests\ui" --tracing=retain-on-failure --screenshot=only-on-failure --output="%PROJECT_DIR%\reports\test-results" --html="%PROJECT_DIR%\reports\sanity_report.html" --self-contained-html --log-file="%PROJECT_DIR%\reports\sanity.log"
exit /b %ERRORLEVEL%
