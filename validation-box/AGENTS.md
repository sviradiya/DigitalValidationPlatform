# Enterprise Validation Box — Workspace Rules

## Environment & Execution
- Run all shell commands in **Command Prompt (`cmd.exe`)** (corporate PowerShell policies block `.ps1`).
- Run Python and pytest via the portable venv binaries (never rely on global `PATH` or `Activate.ps1`):
  - Python: `C:\Users\siddhi.viradiya\Installation\tools\.venv\Scripts\python.exe`
  - Pytest: `C:\Users\siddhi.viradiya\Installation\tools\.venv\Scripts\pytest.exe`
- Set `PLAYWRIGHT_BROWSERS_PATH=C:\Users\siddhi.viradiya\Installation\browsers` (or use `core\run_box.bat` / `core\run_sanity.bat`).

## Project & Secret Discipline
- Always work inside `projects\<project_name>\` for project-specific specs, baselines, tests, and reports.
- Never commit secrets, passwords, or API keys; store `GEMINI_API_KEY`, `LLM_*`, `FIGMA_API_KEY`, `TESTRAIL_*`, and `APP_*` in `.env` (or `projects\<project_name>\.env`).
- Keep generated `pytest` tests decoupled from AI/MCP so daily and CI/CD runs via `core\run_sanity.bat` execute at `$0` AI token cost.

## Directory Layout
- `.agents\rules\` — Modular Antigravity QA rules.
- `core\contracts\` — Shared Pydantic schemas (`ui_schema.py`).
- `core\adapters\` — Platform UI adapters (`web_playwright.py` active, `mobile_appium.py` stub).
- `core\agents\` — Stateless agents (`figma_to_cases.py`, `testrail_sync.py`, `drift_detector.py`, `pom_generator.py`, `delta_updater.py`, `report_exporter.py`, `triage_analyzer.py`).
- `core\orchestrator.py` — Unified CLI (`core\run_box.bat`) supporting `--mode full|drift|delta|sync|report|triage` with semantic hash caching (`<screen>_lock.json`).
- `projects\_template\` — Copy-ready starter skeleton (`specs\baselines\`, `reports\`, `tests\web\pages\`, `tests\mobile\pages\`, `tests\api\`).
