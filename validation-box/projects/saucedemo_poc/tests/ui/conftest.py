"""Shared pytest-playwright fixtures for Validation Box UI sanity suites."""

import logging
import os
from pathlib import Path
from typing import Any, Generator

import pytest
from playwright.sync_api import Browser, Page, Playwright, expect

from pages import CartPage, CheckoutPage, InventoryPage, LoginPage

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STORAGE_STATE = PROJECT_ROOT / "reports" / "storage_state.json"
LOGGER = logging.getLogger("validation_box.runner")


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


@pytest.fixture(scope="session", autouse=True)
def configure_test_id_attribute(playwright: Playwright) -> None:
    """Configure Playwright to match SauceDemo's `data-test` attribute."""
    playwright.selectors.set_test_id_attribute("data-test")
    LOGGER.info("Configured Playwright test_id attribute to 'data-test'")


@pytest.fixture(scope="session")
def base_url(pytestconfig: pytest.Config) -> str:
    """Return target application URL from APP_URL, --base-url, or fallback."""
    cli_url = pytestconfig.getoption("--base-url", default=None)
    return (os.environ.get("APP_URL") or cli_url or "https://www.saucedemo.com").strip().rstrip("/")


@pytest.fixture(scope="session")
def standard_username() -> str:
    """Return standard username from APP_USERNAME env var or SauceDemo demo default."""
    return os.environ.get("APP_USERNAME", "standard_user")


@pytest.fixture(scope="session")
def locked_out_username() -> str:
    """Return locked-out username from LOCKED_OUT_USERNAME env var or SauceDemo demo default."""
    return os.environ.get("LOCKED_OUT_USERNAME", "locked_out_user")


@pytest.fixture(scope="session")
def app_password() -> str:
    """Return application password from APP_PASSWORD env var or SauceDemo demo default."""
    return os.environ.get("APP_PASSWORD", "secret_sauce")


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


@pytest.fixture(scope="session")
def auth_storage_state(
    browser: Browser,
    browser_context_args: dict,
    base_url: str,
    standard_username: str,
    app_password: str,
) -> Any:
    """Reuse STORAGE_STATE_PATH/storage_state.json if present, else log in once per session."""
    if "storage_state" in browser_context_args:
        LOGGER.info("Reusing persisted storage_state: %s", browser_context_args["storage_state"])
        return browser_context_args["storage_state"]

    LOGGER.info("Creating session storage_state via one-time login for '%s'", standard_username)
    context_args = {k: v for k, v in browser_context_args.items() if k != "storage_state"}
    context = browser.new_context(**context_args)
    try:
        page = context.new_page()
        page.set_default_timeout(10_000)
        login_page = LoginPage(page, base_url)
        login_page.goto()
        login_page.login(standard_username, app_password)
        expect(page).to_have_url(f"{base_url}/inventory.html")
        LOGGER.info("Session storage_state initialized successfully")
        return context.storage_state()
    finally:
        context.close()


@pytest.fixture
def app_page(new_context: Any) -> Generator[Page, None, None]:
    """Provide an unauthenticated Playwright page with tracing/screenshots enabled."""
    context = new_context(storage_state={"cookies": [], "origins": []})
    page = context.new_page()
    page.set_default_timeout(10_000)
    yield page


@pytest.fixture
def authenticated_page(new_context: Any, auth_storage_state: Any) -> Generator[Page, None, None]:
    """Provide a pre-authenticated Playwright page using session storage_state."""
    context = new_context(storage_state=auth_storage_state)
    page = context.new_page()
    page.set_default_timeout(10_000)
    yield page


@pytest.fixture
def login_page(app_page: Page, base_url: str) -> LoginPage:
    """Return LoginPage bound to an unauthenticated page."""
    return LoginPage(app_page, base_url)


@pytest.fixture
def inventory_page(authenticated_page: Page, base_url: str) -> InventoryPage:
    """Return InventoryPage bound to an authenticated page."""
    return InventoryPage(authenticated_page, base_url)


@pytest.fixture
def cart_page(authenticated_page: Page, base_url: str) -> CartPage:
    """Return CartPage bound to an authenticated page."""
    return CartPage(authenticated_page, base_url)


@pytest.fixture
def checkout_page(authenticated_page: Page, base_url: str) -> CheckoutPage:
    """Return CheckoutPage bound to an authenticated page."""
    return CheckoutPage(authenticated_page, base_url)
