"""Base Page Object with shared navigation, logging, and header cart locators."""

import logging

from playwright.sync_api import Locator, Page


def slugify_item_name(item_name: str) -> str:
    """Convert a catalog item name into SauceDemo's kebab-case test ID suffix."""
    return item_name.strip().lower().replace(" ", "-")


class BasePage:
    """Shared base class for SauceDemo page objects."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url.rstrip("/")
        self.logger = logging.getLogger(f"saucedemo.pages.{self.__class__.__name__}")

    @property
    def title(self) -> Locator:
        """Return the page section title element."""
        return self.page.get_by_test_id("title")

    @property
    def shopping_cart_link(self) -> Locator:
        """Return the header shopping cart button/link."""
        return self.page.get_by_test_id("shopping-cart-link")

    @property
    def shopping_cart_badge(self) -> Locator:
        """Return the header cart item count badge."""
        return self.page.get_by_test_id("shopping-cart-badge")

    def open(self, path: str = "/") -> None:
        """Navigate to a path relative to the configured base URL."""
        target = f"{self.base_url}{path}"
        self.logger.info("Navigating to %s", target)
        self.page.goto(target)

    def open_cart(self) -> None:
        """Click the header shopping cart icon to navigate to the cart page."""
        self.logger.info("Opening shopping cart from header")
        self.shopping_cart_link.click()
