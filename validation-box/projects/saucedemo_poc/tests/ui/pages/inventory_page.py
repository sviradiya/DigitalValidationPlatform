"""Inventory Page Object for SauceDemo product catalog and sorting."""

from playwright.sync_api import Locator

from .base_page import BasePage, slugify_item_name


class InventoryPage(BasePage):
    """Page object encapsulating the SauceDemo product catalog (`/inventory.html`)."""

    @property
    def sort_dropdown(self) -> Locator:
        """Return the product sort combobox."""
        return self.page.get_by_role("combobox", name="Sort products")

    @property
    def inventory_items(self) -> Locator:
        """Return all product cards rendered in the inventory grid."""
        return self.page.get_by_test_id("inventory-item")

    @property
    def item_names(self) -> Locator:
        """Return all product title elements in display order."""
        return self.page.get_by_test_id("inventory-item-name")

    @property
    def item_prices(self) -> Locator:
        """Return all product price elements in display order."""
        return self.page.get_by_test_id("inventory-item-price")

    def add_to_cart_button(self, item_name: str) -> Locator:
        """Return the Add to cart button for a given product name."""
        return self.page.get_by_test_id(f"add-to-cart-{slugify_item_name(item_name)}")

    def remove_button(self, item_name: str) -> Locator:
        """Return the Remove button for a given product name."""
        return self.page.get_by_test_id(f"remove-{slugify_item_name(item_name)}")

    def goto(self) -> None:
        """Navigate directly to the inventory page."""
        self.logger.info("Opening Inventory page")
        self.open("/inventory.html")

    def sort_by(self, option_label: str) -> None:
        """Select a sort option by visible label."""
        self.logger.info("Selecting sort option '%s'", option_label)
        self.sort_dropdown.select_option(label=option_label)

    def add_item(self, item_name: str) -> None:
        """Add the specified product to the shopping cart."""
        self.logger.info("Adding '%s' to cart", item_name)
        self.add_to_cart_button(item_name).click()

    def remove_item(self, item_name: str) -> None:
        """Remove the specified product from the inventory card action."""
        self.logger.info("Removing '%s' from inventory", item_name)
        self.remove_button(item_name).click()
