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
            # v0.2 T6: LLM suggestion panel region
            assert hasattr(window, "llm_panel")
            assert hasattr(window, "_llm_panel")
            assert hasattr(window, "update_llm_suggestion")
            assert hasattr(window, "set_suggestion_generator")
            assert hasattr(window, "set_current_state")
            assert hasattr(window, "poll_suggestion_future")
            assert hasattr(window, "set_llm_configure_callback")
            # Command history moved to right-side notebook tab
            assert hasattr(window.state_view, "command_history_view")
        finally:
            # Ensure we don't leak a Tk root window.
            window.destroy()

    def test_update_llm_suggestion_updates_labels(self) -> None:
        if not _has_display():
            pytest.skip("No display detected (headless environment)")

        try:
            from ui.main_window import MainWindow

            window = MainWindow()
        except Exception as e:
            pytest.skip(f"Tk unavailable: {e}")

        try:
            window.update_llm_suggestion("play Strike", "no better option")
            assert (
                window._llm_panel._action_label.cget("text")
                == "Suggested action: play Strike"
            )
            # Reason is displayed in a Text widget; just verify it contains the text.
            window._llm_panel._reason_text.configure(state="normal")
            try:
                assert "no better option" in window._llm_panel._reason_text.get(
                    "1.0", "end"
                )
            finally:
                window._llm_panel._reason_text.configure(state="disabled")
        finally:
            window.destroy()
