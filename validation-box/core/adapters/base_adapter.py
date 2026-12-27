"""Abstract base adapter contract for Web and Mobile UI inspection."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from core.contracts.ui_schema import ScreenSpec


class BaseUIAdapter(ABC):
    """Platform-agnostic interface for inspecting live UI screens."""

    @abstractmethod
    def open(self, target: str) -> None:
        """Open a URL (web) or launch an app/activity (mobile)."""

    @abstractmethod
    def get_element_tree(self, screen_name: str = "home") -> ScreenSpec:
        """Extract normalized interactive and semantic elements into a ScreenSpec."""

    @abstractmethod
    def capture_screenshot(self, output_path: Path) -> Path:
        """Capture a visual screenshot of the current screen."""

    @abstractmethod
    def close(self) -> None:
        """Release browser/driver resources cleanly."""

    def __enter__(self) -> "BaseUIAdapter":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
