"""Placeholder fixtures for future Appium mobile sanity suites."""

import os
import pytest


@pytest.fixture(scope="session")
def appium_server_url() -> str:
    """Return Appium server URL from APPIUM_SERVER_URL environment variable."""
    return os.environ.get("APPIUM_SERVER_URL", "http://127.0.0.1:4723").rstrip("/")
