"""Checkout Page Object covering Step One, Overview, and Order Complete."""

from playwright.sync_api import Locator

from .base_page import BasePage


class CheckoutPage(BasePage):
    """Page object encapsulating SauceDemo's multi-step checkout flow."""

    @property
    def first_name_input(self) -> Locator:
        """Return the First Name input field."""
        return self.page.get_by_placeholder("First Name")

    @property
    def last_name_input(self) -> Locator:
        """Return the Last Name input field."""
        return self.page.get_by_placeholder("Last Name")

    @property
    def postal_code_input(self) -> Locator:
        """Return the Zip/Postal Code input field."""
        return self.page.get_by_placeholder("Zip/Postal Code")

    @property
    def cancel_button(self) -> Locator:
        """Return the Cancel button."""
        return self.page.get_by_role("button", name="Cancel")

    @property
    def continue_button(self) -> Locator:
        """Return the Continue button on Step One."""
        return self.page.get_by_role("button", name="Continue")

    @property
    def error_alert(self) -> Locator:
        """Return the validation alert on Checkout Step One."""
        return self.page.get_by_role("alert")

    @property
    def subtotal_label(self) -> Locator:
        """Return the Item total label on Checkout Overview."""
        return self.page.get_by_test_id("subtotal-label")

    @property
    def tax_label(self) -> Locator:
        """Return the Tax label on Checkout Overview."""
        return self.page.get_by_test_id("tax-label")

    @property
    def total_label(self) -> Locator:
        """Return the Total label on Checkout Overview."""
        return self.page.get_by_test_id("total-label")

    @property
    def finish_button(self) -> Locator:
        """Return the Finish button on Checkout Overview."""
        return self.page.get_by_role("button", name="Finish")

    @property
    def complete_header(self) -> Locator:
        """Return the confirmation heading on Checkout Complete."""
        return self.page.get_by_role("heading", name="Thank you for your order!")

    @property
    def back_home_button(self) -> Locator:
        """Return the Back Home button on Checkout Complete."""
        return self.page.get_by_role("button", name="Back Home")

    def fill_customer_info(self, first_name: str, last_name: str, postal_code: str) -> None:
        """Populate customer information on Checkout Step One."""
        self.logger.info(
            "Filling Checkout Step One info for '%s %s' (Postal Code: %s)",
            first_name,
            last_name,
            postal_code,
        )
        self.first_name_input.fill(first_name)
        self.last_name_input.fill(last_name)
        self.postal_code_input.fill(postal_code)

    def continue_checkout(self) -> None:
        """Click Continue on Checkout Step One."""
        self.logger.info("Clicking Continue on Checkout Step One")
        self.continue_button.click()

    def finish_order(self) -> None:
        """Click Finish on Checkout Overview."""
        self.logger.info("Clicking Finish on Checkout Overview")
        self.finish_button.click()

    def back_home(self) -> None:
        """Click Back Home on Checkout Complete."""
        self.logger.info("Clicking Back Home on Checkout Complete")
        self.back_home_button.click()
