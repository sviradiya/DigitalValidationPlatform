---
trigger: model_decision
description: QA automation standards for modular POM, storage_state auth reuse, resilient locators, scoped MCP inspection, TestRail CSV schema, and 3-run stability gate.
---

# QA Automation & TestRail Standards

## Architecture & Auth Reuse
- Structure UI tests using a modular **Page Object Model (POM)** under `projects/<project_name>/tests/ui/pages/` and keep test scenarios in `projects/<project_name>/tests/ui/test_sanity.py`.
- Use `conftest.py` fixtures (`base_url`, `page`, and optional `storage_state.json` auth reuse) so authenticated multi-step apps do not repeat login flows unnecessarily.
- Read credentials and secrets strictly from environment variables.

## Resilient Locators & Assertions
- Use semantic Playwright locators: `get_by_role`, `get_by_label`, `get_by_placeholder`, and `get_by_test_id`.
- Avoid brittle XPath selectors and structural CSS chains.
- Never use hard `time.sleep()`; always use Playwright `expect()` auto-waiting assertions.

## Balanced DOM Inspection (Playwright MCP)
- Use targeted `browser_find` lookups for standard inputs, links, and buttons.
- Use **scoped `browser_snapshot`** on complex containers (modals, dynamic tables, nested iframes, shadow DOM) when needed for accuracy.
- Avoid full-page raw HTML dumps or inline base64 screenshots to stay token-lean.

## Logging & Observability
- Use Python's standard `logging` module (`logging.getLogger(...)`) in all POM page objects (`tests/ui/pages/`) and test verification checkpoints (`tests/ui/test_sanity.py`) to record navigation, user actions, flow transitions, and assertion milestones. Never log passwords, tokens, or secrets.
- Configure `projects/<project_name>/pytest.ini` with `log_level = INFO` and `log_file = reports/sanity.log` (inherited from `projects/_template/pytest.ini`) so logs appear in **both** `reports/sanity_report.html` (per-test expandable log section) and `reports/sanity.log`.
- Log test lifecycle (`=== START ... ===`, `=== PASS ... ===`, `=== FAIL ... ===`) and session summary (`=== SESSION FINISH ===`) in `conftest.py` so pass/fail outcomes and execution flow are traceable in both HTML and `.log` outputs.

## TestRail Compatibility
- Tag generated tests with `@pytest.mark.testrail("C000")` placeholders (or matching TestRail Case IDs) and `@pytest.mark.sanity`.
- Export TestRail-importable UTF-8 CSVs (`projects/<project_name>/reports/test_cases.csv`) with these exact header columns:
  `Title,Sections Hierarchy,Type,Priority,Preconditions,Steps,Expected Result`

## Stability Gate
- Generated sanity suites must pass **3 consecutive runs** via `core\run_sanity.bat <project_name>` with zero flaky failures before completion.
