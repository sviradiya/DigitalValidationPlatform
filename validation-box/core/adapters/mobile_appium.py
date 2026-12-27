"""Stubbed Mobile Appium adapter matching BaseUIAdapter for future Android/iOS support."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from core.adapters.base_adapter import BaseUIAdapter
from core.contracts.ui_schema import ScreenSpec


class MobileAppiumAdapter(BaseUIAdapter):
    """Future Appium UiAutomator2 / XCUITest adapter stub.

    Planned implementation:
      - Connect to `APPIUM_SERVER_URL` using Appium Python Client.
      - Parse `driver.page_source` XML (`android.widget.*` / `XCUIElementType*`)
        into normalized `UIElement` / `ScreenSpec` contracts.
    """

    def __init__(self, capabilities: dict[str, Any] | None = None) -> None:
        self.server_url = os.environ.get("APPIUM_SERVER_URL", "http://127.0.0.1:4723")
        self.capabilities = capabilities or {}
        self._target = ""

    def open(self, target: str) -> None:
        """Connect to an Appium session for the given app package or bundle ID."""
        self._target = target
        raise NotImplementedError(
            "MobileAppiumAdapter is a Sprint 1 stub. Install Appium-Python-Client and "
            "implement UiAutomator2/XCUITest driver initialization when enabling mobile."
        )

    def get_element_tree(self, screen_name: str = "home") -> ScreenSpec:
        """Parse mobile XML view hierarchy into a ScreenSpec."""
        raise NotImplementedError(
            "MobileAppiumAdapter.get_element_tree() is not yet implemented."
        )

    def capture_screenshot(self, output_path: Path) -> Path:
        """Capture a mobile device screenshot via Appium."""
        raise NotImplementedError(
            "MobileAppiumAdapter.capture_screenshot() is not yet implemented."
        )

    def close(self) -> None:
        """Quit the Appium session cleanly."""
        return None
