# SauceDemo Element & Verified Locator Inventory

- **Target URL:** `https://www.saucedemo.com/`
- **Page Title:** `Swag Labs`
- **Locator Note:** SauceDemo uses `data-test="..."` attributes. For `get_by_test_id(...)` in Stage 2, configure `playwright.selectors.set_test_id_attribute("data-test")` in `conftest.py` (or prefer `get_by_role` / `get_by_placeholder`).

---

## 1. Login Page (`/`)

| Element | ARIA Role / Type | Verified Locator | Notes / Validation |
| :--- | :--- | :--- | :--- |
| Username input | `textbox` | `get_by_placeholder("Username")` / `get_by_test_id("username")` | Required field |
| Password input | `textbox` | `get_by_placeholder("Password")` / `get_by_test_id("password")` | `type="password"` |
| Login button | `button` | `get_by_role("button", name="Login")` / `get_by_test_id("login-button")` | Submits login form |
| Error banner | `alert` | `get_by_role("alert")` | Locked out: `"Epic sadface: Sorry, this user has been locked out."`; Empty username: `"Epic sadface: Username is required"` |
| Dismiss error button | `button` | `get_by_role("button", name="Dismiss error")` | Clears error alert |

---

## 2. Inventory Page (`/inventory.html`)

| Element | ARIA Role / Type | Verified Locator | Notes / State Behavior |
| :--- | :--- | :--- | :--- |
| Page title (`Products`) | `generic` | `get_by_test_id("title")` | Text: `"Products"` |
| Burger menu trigger | `button` | `get_by_role("button", name="Open Menu")` | Opens nav (`All Items`, `Dynamic Catalog`, `About`, `Logout`, `Reset App State`, `Close Menu`) |
| Sort dropdown | `combobox` | `get_by_role("combobox", name="Sort products")` / `get_by_test_id("product-sort-container")` | Options: `Name (A to Z)`, `Name (Z to A)`, `Price (low to high)`, `Price (high to low)` |
| Backpack Add to cart | `button` | `get_by_test_id("add-to-cart-sauce-labs-backpack")` | Toggles to `get_by_test_id("remove-sauce-labs-backpack")` (`Remove`) |
| Shopping cart link | `button` (`a[role=button]`) | `get_by_test_id("shopping-cart-link")` | `aria-label` updates `"Cart, empty"` -> `"Cart, 1 items"` |
| Cart item badge | `generic` | `get_by_test_id("shopping-cart-badge")` | Displays count `"1"` when non-empty |

---

## 3. Cart Page (`/cart.html`)

| Element | ARIA Role / Type | Verified Locator | Notes |
| :--- | :--- | :--- | :--- |
| Page title (`Your Cart`) | `generic` | `get_by_test_id("title")` | Text: `"Your Cart"` |
| Item quantity | `generic` | `get_by_test_id("item-quantity")` | Displays `"1"` |
| Item name | `generic` | `get_by_test_id("inventory-item-name")` | E.g. `"Sauce Labs Backpack"` |
| Item price | `generic` | `get_by_test_id("inventory-item-price")` | E.g. `"$29.99"` |
| Remove item button | `button` | `get_by_test_id("remove-sauce-labs-backpack")` / `get_by_role("button", name="Remove")` | Removes item from cart |
| Continue Shopping | `button` | `get_by_role("button", name="Continue Shopping")` / `get_by_test_id("continue-shopping")` | Returns to `/inventory.html` |
| Checkout button | `button` | `get_by_role("button", name="Checkout")` / `get_by_test_id("checkout")` | Navigates to `/checkout-step-one.html` |

---

## 4. Checkout: Your Information (`/checkout-step-one.html`)

| Element | ARIA Role / Type | Verified Locator | Notes / Validation |
| :--- | :--- | :--- | :--- |
| Page title | `generic` | `get_by_test_id("title")` | `"Checkout: Your Information"` |
| First Name input | `textbox` | `get_by_placeholder("First Name")` / `get_by_test_id("firstName")` | Required |
| Last Name input | `textbox` | `get_by_placeholder("Last Name")` / `get_by_test_id("lastName")` | Required |
| Zip/Postal Code input | `textbox` | `get_by_placeholder("Zip/Postal Code")` / `get_by_test_id("postalCode")` | Required |
| Cancel button | `button` | `get_by_role("button", name="Cancel")` / `get_by_test_id("cancel")` | Returns to `/cart.html` |
| Continue button | `button` | `get_by_role("button", name="Continue")` / `get_by_test_id("continue")` | Advances to `/checkout-step-two.html` |
| Validation alert | `alert` | `get_by_role("alert")` | Empty First Name: `"Error: First Name is required"` |

---

## 5. Checkout: Overview & Complete (`/checkout-step-two.html`, `/checkout-complete.html`)

| Element | ARIA Role / Type | Verified Locator | Notes |
| :--- | :--- | :--- | :--- |
| Overview title | `generic` | `get_by_test_id("title")` | `"Checkout: Overview"` |
| Payment / Shipping info | `generic` | `get_by_test_id("payment-info-value")`, `get_by_test_id("shipping-info-value")` | `"SauceCard #31337"`, `"Free Pony Express Delivery!"` |
| Subtotal / Tax / Total | `generic` | `get_by_test_id("subtotal-label")`, `get_by_test_id("tax-label")`, `get_by_test_id("total-label")` | E.g. `$29.99`, `$2.40`, `$32.39` |
| Finish button | `button` | `get_by_role("button", name="Finish")` / `get_by_test_id("finish")` | Completes order -> `/checkout-complete.html` |
| Complete header | `heading` (level 2) | `get_by_role("heading", name="Thank you for your order!")` / `get_by_test_id("complete-header")` | Order confirmation heading |
| Back Home button | `button` | `get_by_role("button", name="Back Home")` / `get_by_test_id("back-to-products")` | Returns to `/inventory.html` with empty cart |
