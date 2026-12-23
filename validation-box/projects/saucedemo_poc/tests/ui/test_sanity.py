"""SauceDemo UI sanity suite mapped from reports/test_cases.csv."""

import logging
import re

import pytest
from playwright.sync_api import expect

from pages import CartPage, CheckoutPage, InventoryPage, LoginPage

BACKPACK_ITEM = "Sauce Labs Backpack"
LOGGER = logging.getLogger("saucedemo.tests.sanity")


@pytest.mark.sanity
@pytest.mark.testrail("C000")
def test_valid_login_redirects_to_inventory(
    login_page: LoginPage,
    base_url: str,
    standard_username: str,
    app_password: str,
) -> None:
    """Verify valid login with standard_user redirects to Inventory page."""
    login_page.goto()
    login_page.login(standard_username, app_password)

    inventory = InventoryPage(login_page.page, base_url)
    expect(login_page.page).to_have_url(re.compile(r".*/inventory\.html$"))
    expect(inventory.title).to_have_text("Products")
    expect(inventory.inventory_items).to_have_count(6)
    LOGGER.info("Verified redirect to /inventory.html with 'Products' header and 6 items")


@pytest.mark.sanity
@pytest.mark.testrail("C000")
def test_locked_out_user_displays_error_alert(
    login_page: LoginPage,
    base_url: str,
    locked_out_username: str,
    app_password: str,
) -> None:
    """Verify locked_out_user login displays locked-out error alert."""
    login_page.goto()
    login_page.login(locked_out_username, app_password)

    expect(login_page.page).to_have_url(f"{base_url}/")
    expect(login_page.error_alert).to_have_text(
        "Epic sadface: Sorry, this user has been locked out."
    )
    LOGGER.info("Verified locked-out alert displayed on login page")


@pytest.mark.sanity
@pytest.mark.testrail("C000")
def test_empty_login_triggers_required_username_and_dismisses(
    login_page: LoginPage,
    base_url: str,
) -> None:
    """Verify empty login submission triggers required username validation."""
    login_page.goto()
    login_page.submit_empty()

    expect(login_page.page).to_have_url(f"{base_url}/")
    expect(login_page.error_alert).to_have_text("Epic sadface: Username is required")
    LOGGER.info("Verified required-username alert displayed")

    login_page.dismiss_error()
    expect(login_page.error_alert).to_be_hidden()
    LOGGER.info("Verified login error alert dismissed cleanly")


@pytest.mark.sanity
@pytest.mark.testrail("C000")
def test_inventory_displays_products_and_supports_price_sorting(
    inventory_page: InventoryPage,
) -> None:
    """Verify Inventory page displays products and supports price sorting."""
    inventory_page.goto()

    expect(inventory_page.title).to_have_text("Products")
    expect(inventory_page.inventory_items).to_have_count(6)

    inventory_page.sort_by("Price (low to high)")

    expect(inventory_page.item_names.first).to_have_text("Sauce Labs Onesie")
    expect(inventory_page.item_prices.first).to_have_text("$7.99")
    expect(inventory_page.item_names.last).to_have_text("Sauce Labs Fleece Jacket")
    expect(inventory_page.item_prices.last).to_have_text("$49.99")
    LOGGER.info("Verified ascending price sort: Sauce Labs Onesie ($7.99) -> Sauce Labs Fleece Jacket ($49.99)")


@pytest.mark.sanity
@pytest.mark.testrail("C000")
def test_adding_item_to_cart_updates_button_state_and_badge(
    inventory_page: InventoryPage,
) -> None:
    """Verify adding an item to cart updates button state and cart badge."""
    inventory_page.goto()
    expect(inventory_page.shopping_cart_link).to_have_accessible_name("Cart, empty")

    inventory_page.add_item(BACKPACK_ITEM)

    expect(inventory_page.remove_button(BACKPACK_ITEM)).to_be_visible()
    expect(inventory_page.shopping_cart_badge).to_have_text("1")
    expect(inventory_page.shopping_cart_link).to_have_accessible_name("Cart, 1 items")
    LOGGER.info("Verified '%s' toggled to Remove and cart badge updated to 1", BACKPACK_ITEM)


@pytest.mark.sanity
@pytest.mark.testrail("C000")
def test_cart_displays_added_item_details_and_supports_removal(
    inventory_page: InventoryPage,
    cart_page: CartPage,
) -> None:
    """Verify Cart page displays added item details and supports removal."""
    inventory_page.goto()
    inventory_page.add_item(BACKPACK_ITEM)
    inventory_page.open_cart()

    expect(cart_page.page).to_have_url(re.compile(r".*/cart\.html$"))
    expect(cart_page.item_quantities.first).to_have_text("1")
    expect(cart_page.item_names.first).to_have_text(BACKPACK_ITEM)
    expect(cart_page.item_prices.first).to_have_text("$29.99")
    LOGGER.info("Verified Cart line item: QTY=1, %s, $29.99", BACKPACK_ITEM)

    cart_page.remove_item(BACKPACK_ITEM)
    expect(cart_page.cart_items).to_have_count(0)
    expect(cart_page.shopping_cart_badge).to_be_hidden()
    LOGGER.info("Verified item removal cleared cart line items and cart badge")


@pytest.mark.sanity
@pytest.mark.testrail("C000")
def test_checkout_step_one_blocks_empty_first_name(
    inventory_page: InventoryPage,
    cart_page: CartPage,
    checkout_page: CheckoutPage,
) -> None:
    """Verify Checkout Step One blocks submission when First Name is empty."""
    inventory_page.goto()
    inventory_page.add_item(BACKPACK_ITEM)
    inventory_page.open_cart()
    cart_page.proceed_to_checkout()

    expect(checkout_page.page).to_have_url(re.compile(r".*/checkout-step-one\.html$"))
    checkout_page.continue_checkout()

    expect(checkout_page.page).to_have_url(re.compile(r".*/checkout-step-one\.html$"))
    expect(checkout_page.error_alert).to_have_text("Error: First Name is required")
    LOGGER.info("Verified Checkout Step One blocked empty First Name submission")


@pytest.mark.sanity
@pytest.mark.testrail("C000")
def test_end_to_end_checkout_completion_calculates_total_and_clears_cart(
    inventory_page: InventoryPage,
    cart_page: CartPage,
    checkout_page: CheckoutPage,
) -> None:
    """Verify end-to-end Checkout completion calculates total and clears cart."""
    inventory_page.goto()
    inventory_page.add_item(BACKPACK_ITEM)
    inventory_page.open_cart()
    cart_page.proceed_to_checkout()

    checkout_page.fill_customer_info("Jane", "Doe", "500081")
    checkout_page.continue_checkout()

    expect(checkout_page.page).to_have_url(re.compile(r".*/checkout-step-two\.html$"))
    expect(checkout_page.subtotal_label).to_have_text("Item total: $29.99")
    expect(checkout_page.tax_label).to_have_text("Tax: $2.40")
    expect(checkout_page.total_label).to_have_text("Total: $32.39")
    LOGGER.info("Verified Checkout Overview totals: Subtotal $29.99, Tax $2.40, Total $32.39")

    checkout_page.finish_order()
    expect(checkout_page.page).to_have_url(re.compile(r".*/checkout-complete\.html$"))
    expect(checkout_page.complete_header).to_be_visible()
    LOGGER.info("Verified Checkout Complete confirmation heading")

    checkout_page.back_home()
    expect(checkout_page.page).to_have_url(re.compile(r".*/inventory\.html$"))
    expect(inventory_page.shopping_cart_link).to_have_accessible_name("Cart, empty")
    LOGGER.info("Verified Back Home returned to /inventory.html with empty cart")
