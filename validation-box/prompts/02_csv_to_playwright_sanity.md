# Stage 2 Prompt: TestRail CSV -> Modular POM Playwright Sanity Suite

> **Usage:** Open a **fresh Antigravity chat** (do NOT continue a Stage 1A or Stage 1B chat), copy the prompt below, and replace `[PROJECT_NAME]` and `[APP_URL]`.

---

```text
Work inside projects/[PROJECT_NAME]/ in this fresh cold-context Stage 2 session.

Inputs:
- Test matrix: projects/[PROJECT_NAME]/reports/test_cases.csv
- Cached spec / locator inventory (if present): projects/[PROJECT_NAME]/specs/*.md
- Live target URL: [APP_URL]

Instructions:
1. Read `projects/[PROJECT_NAME]/reports/test_cases.csv` and any existing `projects/[PROJECT_NAME]/specs/*.md` files (do NOT re-fetch Figma designs).
2. Where locators are unverified or need confirmation, inspect `[APP_URL]` via Playwright MCP using targeted `browser_find` lookups (or scoped `browser_snapshot` for complex modals/tables/iframes/shadow DOM). Do NOT dump full raw HTML or base64 screenshots.
3. Implement a modular Page Object Model (POM) test suite:
   - Put reusable page object classes under `projects/[PROJECT_NAME]/tests/ui/pages/` (e.g., `login_page.py`, `home_page.py`).
   - Put test functions in `projects/[PROJECT_NAME]/tests/ui/test_sanity.py`.
   - Use only resilient semantic locators (`get_by_role`, `get_by_label`, `get_by_placeholder`, `get_by_test_id`); never use brittle XPath.
   - Never use hard `time.sleep()`; always use Playwright `expect()` auto-waiting assertions.
   - If login/multi-step auth is present, support `storage_state.json` auth reuse via `conftest.py` and read credentials strictly from environment variables.
   - Add structured Python `logging` (`logging.getLogger(...)`) in every POM page object (`BasePage` and subclasses) and key test verification checkpoints so navigation, flow steps, and pass/fail outcomes are captured (never log passwords or secrets).
   - Ensure `projects/[PROJECT_NAME]/pytest.ini` configures `log_level = INFO` and `log_file = reports/sanity.log` and `conftest.py` logs test start/pass/fail lifecycle and session finish summary so logs appear in **both** `sanity_report.html` and `sanity.log`.
   - Tag every test with `@pytest.mark.testrail("C000")` (or the matching TestRail Case ID) and `@pytest.mark.sanity`.
4. Run the zero-token launcher in `cmd.exe` **3 consecutive times** to prove stability (zero flaky failures):
   `cmd /c "set APP_URL=[APP_URL] & core\run_sanity.bat [PROJECT_NAME]"`
5. Confirm all 3 consecutive runs pass and report the paths to `projects/[PROJECT_NAME]/reports/sanity_report.html` and `projects/[PROJECT_NAME]/reports/sanity.log` (plus any failure traces/screenshots if a fix was needed).
```
