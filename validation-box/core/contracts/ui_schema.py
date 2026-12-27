"""Shared Pydantic schemas used across all adapters and stateless agents."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Literal, Optional
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class UIElement(BaseModel):
    """Normalized representation of a single interactive or semantic UI control."""

    element_id: str
    name: str
    role: str = "generic"
    label: Optional[str] = None
    placeholder: Optional[str] = None
    test_id: Optional[str] = None
    element_type: Optional[str] = None
    enabled: bool = True
    visible: bool = True
    state: Optional[str] = None
    text: Optional[str] = None
    parent: Optional[str] = None
    source: Literal["figma", "web", "mobile"] = "web"

    def semantic_key(self) -> str:
        """Return a stable normalized key for cross-source matching and delta diffs."""
        if self.test_id:
            return f"{self.role}:tid:{self.test_id.strip().lower()}"
        descriptor = self.label or self.placeholder or self.name or self.text or self.element_id
        normalized = " ".join(descriptor.strip().lower().split())
        return f"{self.role}:{normalized}"

    def fingerprint(self) -> str:
        """Return a deterministic content hash covering locator and state attributes."""
        payload = "|".join([
            self.role,
            self.name or "",
            self.label or "",
            self.placeholder or "",
            self.test_id or "",
            self.element_type or "",
            str(self.enabled),
            str(self.visible),
            self.state or "",
            self.text or "",
        ])
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class ScreenSpec(BaseModel):
    """Normalized UI specification extracted from Figma or a live application screen."""

    screen_name: str
    platform: Literal["web", "mobile", "figma"]
    url_or_source: str
    title: Optional[str] = None
    captured_at: str = Field(default_factory=utc_now_iso)
    elements: list[UIElement] = Field(default_factory=list)
    raw_markdown_path: Optional[str] = None
    screenshot_path: Optional[str] = None

    def semantic_hash(self) -> str:
        """Deterministic hash of meaningful UI elements (ignores timestamps, coords, styling)."""
        element_sigs = sorted(f"{el.semantic_key()}={el.fingerprint()}" for el in self.elements)
        payload = f"{self.platform}|{self.screen_name}|" + ";".join(element_sigs)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


class TestCase(BaseModel):
    """TestRail-compatible test case contract."""

    case_id: str = "C000"
    title: str
    sections_hierarchy: str
    case_type: Literal["Functional", "Negative", "Boundary", "UX"] = "Functional"
    priority: Literal["Critical", "High", "Medium", "Low"] = "High"
    preconditions: str = ""
    steps: str
    expected_result: str
    target_elements: list[str] = Field(default_factory=list)
    content_hash: str = ""

    def ensure_hash(self) -> "TestCase":
        """Populate deterministic content_hash for TestRail duplicate detection."""
        if not self.content_hash:
            raw = f"{self.title.strip().lower()}|{self.sections_hierarchy.strip().lower()}"
            self.content_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
        return self


class DriftWarning(BaseModel):
    """Discrepancy between expected design spec and live application UI."""

    severity: Literal["HIGH", "MEDIUM", "LOW"]
    category: str
    element_name: str
    expected: Optional[str] = None
    actual: Optional[str] = None
    recommendation: str


class DeltaChange(BaseModel):
    """Single element change detected between baseline and current live ScreenSpec."""

    change_type: Literal["ADDED", "MODIFIED", "REMOVED"]
    element_key: str
    before: Optional[UIElement] = None
    after: Optional[UIElement] = None
