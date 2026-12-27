@echo off
setlocal

if "%~1"=="" (
    echo Usage: core\run_sanity.bat ^<project_name^> [web^|mobile^|ui] [screen_name]
    exit /b 1
)

set "ROOT_DIR=%~dp0.."
set "BASE_DIR=%ROOT_DIR%\.."
if not exist "%BASE_DIR%\tools\.venv\Scripts\pytest.exe" (
    if exist "%ROOT_DIR%\..\..\tools\.venv\Scripts\pytest.exe" (
        set "BASE_DIR=%ROOT_DIR%\..\.."
    ) else (
        set "BASE_DIR=C:\Users\siddhi.viradiya\Installation"
    )
)
set "PROJECT_DIR=%ROOT_DIR%\projects\%~1"
set "PLATFORM=%~2"
if "%PLATFORM%"=="" set "PLATFORM=web"
set "SCREEN=%~3"

set "TEST_DIR=%PROJECT_DIR%\tests\%PLATFORM%"
if not exist "%TEST_DIR%\test_*.py" (
    if exist "%PROJECT_DIR%\tests\ui\test_*.py" set "TEST_DIR=%PROJECT_DIR%\tests\ui"
)

set "PYTHON_EXE=%BASE_DIR%\tools\.venv\Scripts\python.exe"
set "PYTEST_EXE=%BASE_DIR%\tools\.venv\Scripts\pytest.exe"
set "PLAYWRIGHT_BROWSERS_PATH=%BASE_DIR%\browsers"

if not exist "%TEST_DIR%" (
    echo [ERROR] Project test directory not found: %TEST_DIR%
    exit /b 1
)

if not exist "%PYTEST_EXE%" (
    echo [ERROR] Portable pytest not found: %PYTEST_EXE%
    exit /b 1
)

if not exist "%PROJECT_DIR%\reports" mkdir "%PROJECT_DIR%\reports"

if "%SCREEN%"=="" (
    set "TARGET_TESTS=%TEST_DIR%"
    set "HTML_REPORT=%PROJECT_DIR%\reports\sanity_report.html"
    set "JUNIT_REPORT=%PROJECT_DIR%\reports\sanity_junit.xml"
    set "LOG_FILE=%PROJECT_DIR%\reports\sanity.log"
) else (
    set "TARGET_TESTS=%TEST_DIR%\test_%SCREEN%_sanity.py"
    if not exist "%TEST_DIR%\test_%SCREEN%_sanity.py" (
        echo [ERROR] Screen test file not found: %TEST_DIR%\test_%SCREEN%_sanity.py
        exit /b 1
    )
    set "HTML_REPORT=%PROJECT_DIR%\reports\%SCREEN%_sanity_report.html"
    set "JUNIT_REPORT=%PROJECT_DIR%\reports\%SCREEN%_sanity_junit.xml"
    set "LOG_FILE=%PROJECT_DIR%\reports\%SCREEN%_sanity.log"
)

"%PYTEST_EXE%" -c "%PROJECT_DIR%\pytest.ini" "%TARGET_TESTS%" --tracing=retain-on-failure --screenshot=only-on-failure --output="%PROJECT_DIR%\reports\test-results" --html="%HTML_REPORT%" --self-contained-html --junitxml="%JUNIT_REPORT%" --log-file="%LOG_FILE%"
set "PYTEST_EXIT=%ERRORLEVEL%"

if exist "%PYTHON_EXE%" (
    if "%SCREEN%"=="" (
        "%PYTHON_EXE%" "%ROOT_DIR%\core\agents\report_exporter.py" --project "%~1" --platform "%PLATFORM%"
    ) else (
        "%PYTHON_EXE%" "%ROOT_DIR%\core\agents\report_exporter.py" --project "%~1" --platform "%PLATFORM%" --screen "%SCREEN%"
    )
)

exit /b %PYTEST_EXIT%
