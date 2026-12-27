"""Platform UI adapter implementations (Web Playwright active, Mobile Appium stub)."""

from core.adapters.base_adapter import BaseUIAdapter
from core.adapters.mobile_appium import MobileAppiumAdapter
from core.adapters.web_playwright import WebPlaywrightAdapter

__all__ = ["BaseUIAdapter", "WebPlaywrightAdapter", "MobileAppiumAdapter"]
