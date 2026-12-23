@echo off
set BASE_DIR=C:\Users\siddhi.viradiya\Installation

set PATH=%BASE_DIR%\tools\python;%BASE_DIR%\tools\python\Scripts;%BASE_DIR%\tools\node;%BASE_DIR%\tools\.venv\Scripts;%PATH%

set PLAYWRIGHT_BROWSERS_PATH=%BASE_DIR%\browsers
set NPM_CONFIG_CACHE=%BASE_DIR%\npm-cache
set PIP_CACHE_DIR=%BASE_DIR%\pip-cache

echo Enterprise Validation Box environment loaded.
