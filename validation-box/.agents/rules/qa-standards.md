---
trigger: model_decision
description: QA automation standards for modular POM, storage_state auth reuse, resilient locators, scoped inspection, TestRail CSV schema, and stability gate.
---

# QA Automation & TestRail Standards

## Architecture & Auth Reuse
- Structure UI tests using a modular **Page Object Model (POM)** under `projects/<project_name>/tests/<platform>/pages/` (`web` or `mobile`) with screen-wise suites in `test_<screen>_sanity.py`.
- Use `conftest.py` fixtures (`base_url`, `app_page` / `page` with `storage_state.json` auth reuse for post-login screens, and `anon_page` for unauthenticated login/negative/auth-guard tests) so authenticated and negative flows coexist cleanly.
- Read credentials and secrets strictly from `.env` / environment variables.

## Resilient Locators & Assertions
- Use semantic Playwright locators: `get_by_role`, `get_by_label`, `get_by_placeholder`, and `get_by_test_id`.
- Avoid brittle XPath selectors and structural CSS chains.
- Never use hard `time.sleep()`; always use Playwright `expect()` auto-waiting assertions.

## TestRail Compatibility & Stability Gate
- Tag generated tests with `@pytest.mark.testrail("C000")` (or synced `Cxxx` IDs) and `@pytest.mark.sanity`.
- Export screen-wise TestRail-importable UTF-8 CSVs (`projects/<project_name>/reports/<screen>_test_cases.csv`) with exact header columns:
  `Title,Sections Hierarchy,Type,Priority,Preconditions,Steps,Expected Result`
- Generated sanity suites should run deterministically via `core\run_sanity.bat <project_name> <platform>` at `$0` AI token cost.
