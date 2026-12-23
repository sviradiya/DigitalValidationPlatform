"""Cart Page Object for SauceDemo shopping cart management."""

from playwright.sync_api import Locator

from .base_page import BasePage, slugify_item_name


class CartPage(BasePage):
    """Page object encapsulating the SauceDemo cart view (`/cart.html`)."""

    @property
    def cart_items(self) -> Locator:
        """Return all line items in the cart."""
        return self.page.get_by_test_id("inventory-item")

    @property
    def item_quantities(self) -> Locator:
        """Return quantity elements for items in the cart."""
        return self.page.get_by_test_id("item-quantity")

    @property
    def item_names(self) -> Locator:
        """Return product name elements for items in the cart."""
        return self.page.get_by_test_id("inventory-item-name")

    @property
    def item_prices(self) -> Locator:
        """Return product price elements for items in the cart."""
        return self.page.get_by_test_id("inventory-item-price")

    @property
    def continue_shopping_button(self) -> Locator:
        """Return the Continue Shopping button."""
        return self.page.get_by_role("button", name="Continue Shopping")

    @property
    def checkout_button(self) -> Locator:
        """Return the Checkout button."""
        return self.page.get_by_role("button", name="Checkout")

    def remove_button(self, item_name: str) -> Locator:
        """Return the Remove button for a cart item."""
        return self.page.get_by_test_id(f"remove-{slugify_item_name(item_name)}")

    def goto(self) -> None:
        """Navigate directly to the cart page."""
        self.logger.info("Opening Cart page")
        self.open("/cart.html")

    def remove_item(self, item_name: str) -> None:
        """Remove an item from the cart."""
        self.logger.info("Removing '%s' from cart", item_name)
        self.remove_button(item_name).click()

    def proceed_to_checkout(self) -> None:
        """Proceed from the cart page to Checkout Step One."""
        self.logger.info("Clicking Checkout to proceed to Checkout Step One")
        self.checkout_button.click()
