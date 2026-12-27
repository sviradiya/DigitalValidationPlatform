"""Agent 4 (Automation Author): Generate modular POM classes and pytest sanity suites."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from core.contracts.ui_schema import ScreenSpec, TestCase, UIElement
from core.utils import call_llm_json, extract_route_path, is_auth_screen, read_json, slugify


def _pascal_case(name: str) -> str:
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", name) if p]
    return "".join(p.capitalize() for p in parts) or "Screen"


def _snake_case(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip()).strip("_").lower()
    if cleaned and cleaned[0].isdigit():
        cleaned = f"el_{cleaned}"
    return cleaned or "element"


def _build_locator_expr(el: UIElement) -> str:
    """Choose the most resilient semantic Playwright locator without XPath."""
    if el.test_id:
        return f"self.page.get_by_test_id({el.test_id!r})"
    if el.placeholder:
        return f"self.page.get_by_placeholder({el.placeholder!r})"
    if el.role in {"button", "link", "combobox", "checkbox", "radio", "heading"} and (el.label or el.text):
        target_name = (el.label or el.text or el.name).strip()
        return f"self.page.get_by_role({el.role!r}, name={target_name!r})"
    if el.label:
        return f"self.page.get_by_label({el.label!r})"
    return f"self.page.get_by_text({(el.text or el.name)!r})"


def _render_web_pom(screen_name: str, spec: ScreenSpec) -> str:
    cls_name = f"{_pascal_case(screen_name)}Page"
    locator_lines: list[str] = []
    used_attrs: set[str] = set()
    resolved_attrs: list[tuple[str, UIElement]] = []

    for idx, el in enumerate(spec.elements[:20]):
        base = _snake_case(el.name)
        attr = base if base not in used_attrs else f"{base}_{idx + 1}"
        used_attrs.add(attr)
        resolved_attrs.append((attr, el))
        expr = _build_locator_expr(el)
        locator_lines.append(f"        self.{attr}: Locator = {expr}")

    if not locator_lines:
        locator_lines.append('        self.root: Locator = self.page.locator("body")')

    locators_block = "\n".join(locator_lines)
    route_path = extract_route_path(spec.url_or_source)
    auth_screen = is_auth_screen(screen_name, spec.elements)

    user_attr = next((a for a, el in resolved_attrs if el.role == "textbox" and el.element_type != "password"), None)
    pass_attr = next((a for a, el in resolved_attrs if el.element_type == "password"), None)
    submit_attr = next((a for a, el in resolved_attrs if el.role == "button"), None)

    login_helper = ""
    if auth_screen and user_attr and pass_attr and submit_attr:
        login_helper = f'''
    def submit_credentials(self, username: str, password: str) -> None:
        """Fill username/password and click submit."""
        self.{user_attr}.first.fill(username)
        self.{pass_attr}.first.fill(password)
        self.{submit_attr}.first.click()
'''

    return f'''"""Page Object Model for {screen_name} ({spec.url_or_source})."""

from playwright.sync_api import Locator, Page, expect


class {cls_name}:
    """Encapsulates resilient semantic locators and sanity actions for {screen_name}."""

    ROUTE_PATH = {route_path!r}

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url.rstrip("/")
{locators_block}

    def open(self) -> None:
        """Navigate to the screen URL (avoiding duplicate path segments) and verify readiness."""
        target = self.base_url
        if self.ROUTE_PATH and not self.base_url.endswith(self.ROUTE_PATH):
            target = f"{{self.base_url}}{{self.ROUTE_PATH}}"
        self.page.goto(target, wait_until="domcontentloaded")
        expect(self.page.locator("body")).to_be_visible()
{login_helper}'''


def _render_web_tests(
    screen_name: str,
    spec: ScreenSpec,
    cases: list[TestCase],
) -> tuple[str, list[str]]:
    cls_name = f"{_pascal_case(screen_name)}Page"
    module_name = f"{slugify(screen_name)}_page"

    # Build lookup of element attribute names matching _render_web_pom
    attr_by_key: dict[str, tuple[str, UIElement]] = {}
    used_attrs: set[str] = set()
    for idx, el in enumerate(spec.elements[:20]):
        base = _snake_case(el.name)
        attr = base if base not in used_attrs else f"{base}_{idx + 1}"
        used_attrs.add(attr)
        attr_by_key[el.semantic_key()] = (attr, el)

    auth_screen = is_auth_screen(screen_name, spec.elements)
    has_login_helper = auth_screen and any(el.element_type == "password" for el in spec.elements)
    page_fixture = "anon_page" if auth_screen else "page"

    header = f'''"""Deterministic pytest-playwright sanity suite for {screen_name} ($0 AI runtime cost)."""

import os
import re
import pytest
from playwright.sync_api import Page, expect

from .pages.{module_name} import {cls_name}
'''

    blocks: list[str] = []
    for idx, tc in enumerate(cases, start=1):
        fn_name = f"test_{tc.case_id.lower()}_{_snake_case(tc.title)[:45]}"
        title_low = tc.title.lower()

        if has_login_helper and "valid login" in title_low:
            blocks.append(
                f'@pytest.mark.sanity\n'
                f'@pytest.mark.testrail("{tc.case_id}")\n'
                f'@pytest.mark.skipif(not (os.environ.get("APP_USERNAME") and os.environ.get("APP_PASSWORD")), '
                f'reason="Set APP_USERNAME and APP_PASSWORD in .env to run positive login")\n'
                f'def {fn_name}({page_fixture}: Page, base_url: str) -> None:\n'
                f'    """{tc.title}"""\n'
                f'    screen = {cls_name}({page_fixture}, base_url)\n'
                f'    screen.open()\n'
                f'    login_url = {page_fixture}.url\n'
                f'    screen.submit_credentials(os.environ["APP_USERNAME"], os.environ["APP_PASSWORD"])\n'
                f'    expect({page_fixture}).not_to_have_url(login_url)\n'
            )
            continue

        if has_login_helper and ("invalid" in title_low or "unauthorized" in title_low):
            blocks.append(
                f'@pytest.mark.sanity\n'
                f'@pytest.mark.testrail("{tc.case_id}")\n'
                f'def {fn_name}({page_fixture}: Page, base_url: str) -> None:\n'
                f'    """{tc.title}"""\n'
                f'    screen = {cls_name}({page_fixture}, base_url)\n'
                f'    screen.open()\n'
                f'    screen.submit_credentials("invalid_user_xyz", "wrong_pass_123")\n'
                f'    expect({page_fixture}).to_have_url(re.compile(r"login|auth|signin", re.I))\n'
            )
            continue

        if has_login_helper and ("empty" in title_low or "whitespace" in title_low or "required" in title_low):
            blocks.append(
                f'@pytest.mark.sanity\n'
                f'@pytest.mark.testrail("{tc.case_id}")\n'
                f'def {fn_name}({page_fixture}: Page, base_url: str) -> None:\n'
                f'    """{tc.title}"""\n'
                f'    screen = {cls_name}({page_fixture}, base_url)\n'
                f'    screen.open()\n'
                f'    screen.submit_credentials("", "")\n'
                f'    expect({page_fixture}).to_have_url(re.compile(r"login|auth|signin", re.I))\n'
                f'    screen.submit_credentials("   ", "   ")\n'
                f'    expect({page_fixture}).to_have_url(re.compile(r"login|auth|signin", re.I))\n'
            )
            continue

        assertions: list[str] = []
        matched_targets: list[tuple[str, UIElement]] = [
            attr_by_key[key] for key in tc.target_elements if key in attr_by_key
        ]
        if not matched_targets:
            matched_targets = [
                (attr, el)
                for attr, el in attr_by_key.values()
                if el.name and el.name.strip().lower() in title_low
            ]
        if not matched_targets and "loads with primary" in title_low:
            matched_targets = list(attr_by_key.values())[:3]

        for attr, el in matched_targets:
            assertions.append(f"    expect(screen.{attr}.first).to_be_visible()")
            if el.role == "textbox" and el.enabled:
                assertions.append(f'    screen.{attr}.first.fill("validation_sample")')
                assertions.append(f'    expect(screen.{attr}.first).to_have_value("validation_sample")')
            elif el.role == "button" and el.enabled:
                assertions.append(f"    expect(screen.{attr}.first).to_be_enabled()")

        if not assertions:
            assertions.append(f'    expect({page_fixture}.locator("body")).to_be_visible()')

        body = "\n".join(assertions)
        blocks.append(
            f'@pytest.mark.sanity\n'
            f'@pytest.mark.testrail("{tc.case_id}")\n'
            f'def {fn_name}({page_fixture}: Page, base_url: str) -> None:\n'
            f'    """{tc.title}"""\n'
            f'    screen = {cls_name}({page_fixture}, base_url)\n'
            f'    screen.open()\n'
            f'{body}\n'
        )

    return header, blocks


def _render_mobile_stub(screen_name: str, cases: list[TestCase]) -> tuple[str, str]:
    cls_name = f"{_pascal_case(screen_name)}MobilePage"
    pom_code = f'''"""Stubbed Mobile Page Object for {screen_name} (Appium future adapter)."""


class {cls_name}:
    """Placeholder Page Object for Appium mobile elements."""

    def __init__(self, driver) -> None:
        self.driver = driver
'''
    lines = [
        f'"""Stubbed mobile sanity suite for {screen_name}."""',
        "",
        "import pytest",
        "",
    ]
    for tc in cases:
        fn_name = f"test_mobile_{tc.case_id.lower()}_{_snake_case(tc.title)[:40]}"
        lines.extend([
            f'@pytest.mark.testrail("{tc.case_id}")',
            '@pytest.mark.skip(reason="Mobile Appium adapter is stubbed in Sprint 1")',
            f"def {fn_name}() -> None:",
            f'    """{tc.title}"""',
            "    pass",
            "",
        ])
    return pom_code, "\n".join(lines)


def _llm_generate_pom_and_tests(
    screen_name: str,
    platform: str,
    spec: ScreenSpec,
    cases: list[TestCase],
) -> tuple[str, str]:
    """Generate modular POM and pytest code via a single stateless LLM call."""
    auth_rule = ""
    if is_auth_screen(screen_name, spec.elements):
        auth_rule = (
            " For login/auth/negative/unauthorized tests, accept `anon_page: Page` fixture "
            "(unauthenticated context ignoring storage_state.json) instead of `page`; read valid "
            "credentials from `os.environ['APP_USERNAME']` and `os.environ['APP_PASSWORD']` "
            "(using `pytest.mark.skipif` if unset for the positive test only), and always run "
            "invalid-credential and empty/whitespace edge-case tests checking URL retention and "
            "visible alert/validation feedback without guessing unverified exact copy."
        )
    system_prompt = (
        "You are a senior test automation architect. Given mapped TestCases and a compact ScreenSpec, "
        "return strict JSON with two string fields: 'page_object_code' and 'test_code'. "
        "Rules: use pytest-playwright (or Appium stub if mobile), semantic locators only "
        "(get_by_role, get_by_label, get_by_placeholder, get_by_test_id), playwright expect() "
        "auto-waiting assertions, NO XPath, NO time.sleep(), and tag every test with "
        "@pytest.mark.testrail('Cxxx') and @pytest.mark.sanity. Import the POM relatively from .pages. "
        "In the POM `open()`, navigate to `base_url` plus the screen's route path from `url_or_source` "
        "(without duplicating path segments if `base_url` already includes it)." + auth_rule
    )
    payload = {
        "screen_name": screen_name,
        "platform": platform,
        "spec": spec.model_dump(exclude={"captured_at", "raw_markdown_path", "screenshot_path"}),
        "test_cases": [c.model_dump() for c in cases],
    }
    res = call_llm_json(system_prompt, json.dumps(payload, ensure_ascii=False), complexity="complex")
    return res["page_object_code"], res["test_code"]


def run_pom_generator(
    project_dir: Path,
    screen_name: str,
    platform: str,
    live_spec: ScreenSpec,
    mapped_cases: Optional[list[TestCase]] = None,
    incremental: bool = False,
    dry_run: bool = False,
) -> tuple[Path, Path]:
    """Generate POM class under tests/<platform>/pages/ and tests in test_sanity.py."""
    clean_screen = slugify(screen_name)
    if mapped_cases is None:
        mapped_path = project_dir / "reports" / f"{clean_screen}_test_cases_mapped.json"
        if not mapped_path.is_file():
            mapped_path = project_dir / "reports" / "test_cases_mapped.json"
        raw = read_json(mapped_path)
        items = raw.get("cases", raw) if isinstance(raw, dict) else raw
        mapped_cases = [TestCase(**item) for item in items]

    tests_dir = project_dir / "tests" / platform
    pages_dir = tests_dir / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    (tests_dir / "__init__.py").touch(exist_ok=True)
    (pages_dir / "__init__.py").touch(exist_ok=True)

    pom_path = pages_dir / f"{clean_screen}_page.py"
    test_path = tests_dir / f"test_{clean_screen}_sanity.py"

    if platform == "mobile":
        pom_code, test_code = _render_mobile_stub(clean_screen, mapped_cases)
        pom_path.write_text(pom_code, encoding="utf-8")
        test_path.write_text(test_code, encoding="utf-8")
        return pom_path, test_path

    if dry_run:
        pom_code = _render_web_pom(clean_screen, live_spec)
        header, blocks = _render_web_tests(clean_screen, live_spec, mapped_cases)
        pom_path.write_text(pom_code, encoding="utf-8")

        if incremental and test_path.is_file():
            existing = test_path.read_text(encoding="utf-8")
            appended = [
                blk for tc, blk in zip(mapped_cases, blocks)
                if f'@pytest.mark.testrail("{tc.case_id}")' not in existing
            ]
            if appended:
                test_path.write_text(existing.rstrip() + "\n\n\n" + "\n\n".join(appended), encoding="utf-8")
        else:
            test_path.write_text(header.rstrip() + "\n\n\n" + "\n\n".join(blocks), encoding="utf-8")
    else:
        pom_code, test_code = _llm_generate_pom_and_tests(clean_screen, platform, live_spec, mapped_cases)
        pom_path.write_text(pom_code, encoding="utf-8")
        if incremental and test_path.is_file():
            existing = test_path.read_text(encoding="utf-8")
            test_path.write_text(existing.rstrip() + "\n\n# --- Incremental Delta Cases ---\n" + test_code, encoding="utf-8")
        else:
            test_path.write_text(test_code, encoding="utf-8")

    return pom_path, test_path
