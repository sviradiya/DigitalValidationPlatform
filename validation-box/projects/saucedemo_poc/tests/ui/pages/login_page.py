"""Login Page Object for SauceDemo authentication flows."""

from playwright.sync_api import Locator

from .base_page import BasePage


class LoginPage(BasePage):
    """Page object encapsulating SauceDemo's login form and error banner."""

    @property
    def username_input(self) -> Locator:
        """Return the Username input field."""
        return self.page.get_by_placeholder("Username")

    @property
    def password_input(self) -> Locator:
        """Return the Password input field."""
        return self.page.get_by_placeholder("Password")

    @property
    def login_button(self) -> Locator:
        """Return the Login submit button."""
        return self.page.get_by_role("button", name="Login")

    @property
    def error_alert(self) -> Locator:
        """Return the validation/auth error alert banner."""
        return self.page.get_by_role("alert")

    @property
    def dismiss_error_button(self) -> Locator:
        """Return the button that dismisses the error alert."""
        return self.page.get_by_role("button", name="Dismiss error")

    def goto(self) -> None:
        """Open the SauceDemo login page."""
        self.logger.info("Opening Login page")
        self.open("/")

    def login(self, username: str, password: str) -> None:
        """Fill credentials and submit the login form."""
        self.logger.info("Submitting login credentials for user '%s'", username)
        self.username_input.fill(username)
        self.password_input.fill(password)
        self.login_button.click()

    def submit_empty(self) -> None:
        """Submit the login form with blank fields."""
        self.logger.info("Submitting empty login form")
        self.login_button.click()

    def dismiss_error(self) -> None:
        """Dismiss the active login error alert."""
        self.logger.info("Dismissing login error alert")
        self.dismiss_error_button.click()
