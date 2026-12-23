# Enterprise Validation Box — Workspace Rules

## Environment & Execution
- Run all shell commands in **Command Prompt (`cmd.exe`)** (corporate PowerShell policies block `.ps1`).
- Run Python and pytest via the portable venv binaries (never rely on global `PATH` or `Activate.ps1`):
  - Python: `C:\Users\siddhi.viradiya\Installation\tools\.venv\Scripts\python.exe` (`..\tools\.venv\Scripts\python.exe`)
  - Pytest: `C:\Users\siddhi.viradiya\Installation\tools\.venv\Scripts\pytest.exe` (`..\tools\.venv\Scripts\pytest.exe`)
- Set `PLAYWRIGHT_BROWSERS_PATH=C:\Users\siddhi.viradiya\Installation\browsers` (or run `..\activate_validation_box.bat`).

## Project & Context Discipline
- Always work inside `projects\<project_name>\` for project-specific specs, tests, and reports.
- Keep **Stage 1 (Discovery / Test Case Design)** and **Stage 2 (POM Code Generation)** in separate conversations ("cold context") so heavy design or DOM payloads are not re-sent across turns.
- Pre-trim raw Figma JSON exports with `core\figma_trimmer.py` before LLM review.
- Never commit secrets, passwords, or API keys; read tokens and credentials from environment variables (e.g., `FIGMA_API_KEY`, `APP_URL`, `APP_USERNAME`, `APP_PASSWORD`).

## Directory Layout
- `.agents\rules\` — Modular QA rules loaded on demand.
- `core\` — Zero-token Python utilities and `.bat` launchers.
- `prompts\` — Reusable prompts (`01_figma_to_testrail_csv.md`, `01b_url_to_testrail_csv.md`, `02_csv_to_playwright_sanity.md`).
- `projects\_template\` — Copy-ready starter skeleton (`specs\`, `reports\`, `tests\ui\pages\`, `tests\api\`).
