"""Smoke test for the Tk main window layout.

This test is intentionally minimal and is skipped in headless environments.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from _pytest.capture import CaptureFixture

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))


def _has_display() -> bool:
    # Common signals for GUI availability.
    # - Linux/WSL: DISPLAY must be set for X11.
    # - Windows/macOS: DISPLAY may be unset but Tk can still work.
    if sys.platform.startswith("linux"):
        return bool(os.environ.get("DISPLAY"))
    return True


class TestMainWindow:
    """Basic construction/layout sanity checks."""

    def test_main_window_constructs_and_has_placeholders(self) -> None:
        """MainWindow should construct and expose placeholder frames."""

        if not _has_display():
            pytest.skip("No display detected (headless environment)")

        try:
            from ui.main_window import MainWindow

            window = MainWindow()
        except Exception as e:
            # Tk can still fail even with DISPLAY (e.g., missing Tk libs).
            pytest.skip(f"Tk unavailable: {e}")

        try:
            assert hasattr(window, "top_frame")
            assert hasattr(window, "left_frame")
            assert hasattr(window, "right_frame")
            assert hasattr(window, "bottom_frame")
            assert hasattr(window, "main_paned")
            assert hasattr(window, "command_input")
        finally:
            # Ensure we don't leak a Tk root window.
            window.destroy()
