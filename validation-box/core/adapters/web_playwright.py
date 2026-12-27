"""Active Web UI adapter powered by headless Playwright."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from core.adapters.base_adapter import BaseUIAdapter
from core.contracts.ui_schema import ScreenSpec, UIElement

_EXTRACT_JS = """
() => {
  const selector = [
    'input:not([type="hidden"])',
    'button',
    'a[href]',
    'select',
    'textarea',
    '[role="button"]',
    '[role="textbox"]',
    '[role="link"]',
    '[role="checkbox"]',
    '[role="radio"]',
    '[role="combobox"]',
    '[role="alert"]',
    '[data-testid]',
    '[data-test]',
    'h1',
    'h2'
  ].join(', ');

  const inferRole = (el) => {
    const explicit = el.getAttribute('role');
    if (explicit) return explicit.toLowerCase();
    const tag = el.tagName.toLowerCase();
    if (tag === 'button') return 'button';
    if (tag === 'a') return 'link';
    if (tag === 'select') return 'combobox';
    if (tag === 'textarea') return 'textbox';
    if (tag === 'h1' || tag === 'h2') return 'heading';
    if (tag === 'input') {
      const t = (el.getAttribute('type') || 'text').toLowerCase();
      if (t === 'submit' || t === 'button' || t === 'reset') return 'button';
      if (t === 'checkbox') return 'checkbox';
      if (t === 'radio') return 'radio';
      return 'textbox';
    }
    return 'generic';
  };

  const getLabel = (el) => {
    const aria = el.getAttribute('aria-label');
    if (aria && aria.trim()) return aria.trim();
    if (el.id) {
      const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (lbl && lbl.innerText.trim()) return lbl.innerText.trim();
    }
    const parentLabel = el.closest('label');
    if (parentLabel && parentLabel.innerText.trim()) return parentLabel.innerText.trim();
    if (el.tagName.toLowerCase() === 'input' && ['submit', 'button'].includes((el.type || '').toLowerCase())) {
      return (el.value || '').trim() || null;
    }
    const text = (el.innerText || '').trim();
    return text ? text.slice(0, 100) : null;
  };

  const isVisible = (el) => {
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  };

  const seen = new Set();
  const out = [];
  for (const el of document.querySelectorAll(selector)) {
    if (seen.has(el)) continue;
    seen.add(el);
    if (!isVisible(el)) continue;

    const role = inferRole(el);
    const label = getLabel(el);
    const placeholder = el.getAttribute('placeholder') || null;
    const testId = el.getAttribute('data-testid') || el.getAttribute('data-test') || null;
    const elType = el.getAttribute('type') || el.tagName.toLowerCase();
    const disabled = Boolean(el.disabled) || el.getAttribute('aria-disabled') === 'true';
    const invalid = el.getAttribute('aria-invalid') === 'true';
    const checked = typeof el.checked === 'boolean' ? el.checked : null;
    const text = (el.innerText || '').trim().slice(0, 160) || null;
    const parentEl = el.closest('form, nav, header, main, footer, [role="dialog"], section');
    const parentName = parentEl
      ? (parentEl.getAttribute('aria-label') || parentEl.getAttribute('data-testid') || parentEl.tagName.toLowerCase())
      : null;

    let state = null;
    if (disabled) state = 'disabled';
    else if (invalid) state = 'error';
    else if (checked === true) state = 'selected';

    const name = label || placeholder || testId || text || `${role}_${out.length + 1}`;
    out.push({
      element_id: testId || el.id || `${role}_${out.length + 1}`,
      name,
      role,
      label,
      placeholder,
      test_id: testId,
      element_type: elType,
      enabled: !disabled,
      visible: true,
      state,
      text,
      parent: parentName,
      source: 'web'
    });
  }
  return { title: document.title || '', url: window.location.href, elements: out };
}
"""


class WebPlaywrightAdapter(BaseUIAdapter):
    """Headless Chromium adapter for live Web UI element inspection."""

    def __init__(
        self,
        headless: bool = True,
        storage_state_path: Optional[Path] = None,
        use_storage_state: bool = True,
    ) -> None:
        self._headless = headless
        self._storage_state_path = storage_state_path
        self._use_storage_state = use_storage_state
        self._pw: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._target_url: str = ""

    def open(self, target: str) -> None:
        """Launch headless Chromium and navigate to the target URL."""
        self._target_url = target
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self._headless)

        ctx_kwargs: dict = {"viewport": {"width": 1280, "height": 800}, "locale": "en-US"}
        if self._use_storage_state:
            state_env = os.environ.get("STORAGE_STATE_PATH")
            state_file = Path(state_env) if state_env else self._storage_state_path
            if state_file and state_file.is_file():
                ctx_kwargs["storage_state"] = str(state_file)

        self._context = self._browser.new_context(**ctx_kwargs)
        self._page = self._context.new_page()
        self._page.set_default_timeout(30_000)
        self._page.goto(target, wait_until="domcontentloaded")
        try:
            self._page.wait_for_load_state("networkidle", timeout=5_000)
        except Exception:
            # Some SPAs keep long-lived sockets open; DOMContentLoaded is sufficient.
            pass

    def get_element_tree(self, screen_name: str = "home") -> ScreenSpec:
        """Extract visible interactive and semantic elements into a ScreenSpec."""
        if self._page is None:
            raise RuntimeError("Adapter must be opened before calling get_element_tree().")

        raw = self._page.evaluate(_EXTRACT_JS)
        elements = [UIElement(**item) for item in raw.get("elements", [])]
        return ScreenSpec(
            screen_name=screen_name,
            platform="web",
            url_or_source=raw.get("url") or self._target_url,
            title=raw.get("title") or None,
            elements=elements,
        )

    def capture_screenshot(self, output_path: Path) -> Path:
        """Save a PNG screenshot of the active page."""
        if self._page is None:
            raise RuntimeError("Adapter must be opened before calling capture_screenshot().")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self._page.screenshot(path=str(output_path), full_page=True)
        return output_path

    def close(self) -> None:
        """Close Playwright page, context, browser, and runtime."""
        if self._context is not None:
            self._context.close()
            self._context = None
        if self._browser is not None:
            self._browser.close()
            self._browser = None
        if self._pw is not None:
            self._pw.stop()
            self._pw = None
        self._page = None
