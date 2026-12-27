"""Shared pytest-playwright fixtures for Validation Box Web UI sanity suites."""

import logging
import os
from pathlib import Path
from typing import Any, Generator
from dotenv import load_dotenv
import pytest
from playwright.sync_api import Browser, Page

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parents[1]
DEFAULT_STORAGE_STATE = PROJECT_ROOT / "reports" / "storage_state.json"
LOGGER = logging.getLogger("validation_box.runner")

# Precedence: Shell env vars > projects/<name>/.env > workspace .env
if (PROJECT_ROOT / ".env").is_file():
    load_dotenv(PROJECT_ROOT / ".env", override=False)
if (WORKSPACE_ROOT / ".env").is_file():
    load_dotenv(WORKSPACE_ROOT / ".env", override=False)


@pytest.hookimpl(wrapper=True, trylast=True)
def pytest_runtest_call(item: pytest.Item) -> Generator[None, Any, Any]:
    """Log test start, TestRail Case ID, and pass/fail outcome for HTML & .log reports."""
    testrail_marker = item.get_closest_marker("testrail")
    case_id = testrail_marker.args[0] if testrail_marker and testrail_marker.args else "N/A"
    LOGGER.info("=== START %s (TestRail: %s) ===", item.name, case_id)
    try:
        result = yield
    except Exception as exc:
        LOGGER.error("=== FAIL %s: %s ===", item.name, exc)
        raise
    LOGGER.info("=== PASS %s ===", item.name)
    return result


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Log overall session completion status to the sanity log file."""
    LOGGER.info(
        "=== SESSION FINISH: collected=%d failed=%d exitstatus=%d ===",
        session.testscollected,
        session.testsfailed,
        exitstatus,
    )


@pytest.fixture(scope="session")
def base_url(pytestconfig: pytest.Config) -> str:
    """Return target application URL from APP_URL, --base-url, or fallback."""
    cli_url = pytestconfig.getoption("--base-url", default=None)
    return (os.environ.get("APP_URL") or cli_url or "http://localhost:3000").strip().rstrip("/")


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict) -> dict:
    """Configure deterministic viewport/locale and optional storage_state.json auth reuse."""
    args = {
        **browser_context_args,
        "viewport": {"width": 1280, "height": 800},
        "locale": "en-US",
    }
    state_override = os.environ.get("STORAGE_STATE_PATH")
    state_path = Path(state_override) if state_override else DEFAULT_STORAGE_STATE
    if state_path.is_file():
        args["storage_state"] = str(state_path)
    return args


@pytest.fixture
def app_page(page: Page, base_url: str) -> Generator[Page, None, None]:
    """Provide base Playwright page fixture pre-configured with a clean timeout."""
    page.set_default_timeout(30_000)
    page.set_default_navigation_timeout(30_000)
    yield page


@pytest.fixture
def anon_page(browser: Browser) -> Generator[Page, None, None]:
    """Provide an isolated unauthenticated Page (ignores storage_state.json).

    Use for login, invalid-credential, edge-case, and unauthorized-redirect tests.
    """
    context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="en-US")
    page = context.new_page()
    page.set_default_timeout(30_000)
    page.set_default_navigation_timeout(30_000)
    try:
        yield page
    finally:
        context.close()
