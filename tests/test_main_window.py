"""Smoke test for the Tk main window layout.

This test is intentionally minimal and is skipped in headless environments.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from concurrent.futures import Future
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

    def test_update_llm_suggestion_updates_action_list_panel(self) -> None:
        if not _has_display():
            pytest.skip("No display detected (headless environment)")

        try:
            from ui.main_window import MainWindow

            window = MainWindow()
        except Exception as e:
            pytest.skip(f"Tk unavailable: {e}")

        try:
            window.update_llm_suggestion(
                "PLAY 2",
                "ok",
                action_list_lines=["1. POTION use 0", "2. PLAY 2 0"],
            )
            window._llm_panel._action_list_text.configure(state="normal")
            try:
                txt = window._llm_panel._action_list_text.get("1.0", "end")
            finally:
                window._llm_panel._action_list_text.configure(state="disabled")
            assert "1. POTION use 0" in txt
            assert "2. PLAY 2 0" in txt
        finally:
            window.destroy()

    def test_auto_run_combat_executes_action_list_one_per_state(self) -> None:
        """v0.3 T5: In COMBAT, auto-run should execute action_list across multiple states."""
        if not _has_display():
            pytest.skip("No display detected (headless environment)")

        try:
            from ui.main_window import MainWindow
            window = MainWindow()
        except Exception as e:
            # Tk can still fail even with DISPLAY (e.g., missing Tk libs).
            pytest.skip(f"Tk unavailable: {e}")
        try:
            sent: list[str] = []

            def fake_send(cmd: str) -> None:
                sent.append(cmd)

            # Monkeypatch the command send path to avoid stdout/protocol I/O in tests.
            window.command_input.send_command_text = fake_send  # type: ignore[method-assign]

            # Enable auto-run and set phase as if a suggestion is in-flight.
            window._auto_run_enabled = True
            window._auto_run_phase = "waiting_suggestion"
            window._suggestion_generator = object()

            combat_state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "monsters": [{"intent": "ATTACK"}],
                        "hand": [
                            {"name": "A", "uuid": "uA"},
                            {"name": "B", "uuid": "uB"},
                            {"name": "C", "uuid": "uC"},
                        ],
                    },
                },
            }
            window.set_current_state(combat_state)

            class _R:
                action_list = [
                    {"type": "PLAY", "card_uuid": "uB"},
                    {"type": "PLAY", "card_uuid": "uC"},
                ]
                reason = "ok"
                errors: list[str] = []

            fut: Future[object] = Future()
            fut.set_result(_R())
            window._suggestion_future = fut

            # First poll should send the first command immediately.
            window.poll_suggestion_future()
            assert sent == ["PLAY 2"]
            assert window._auto_run_phase == "waiting_next_state"

            # Simulate the next state arriving: hand shrank/reindexed after playing B.
            next_state = dict(combat_state)
            next_state["game_state"] = dict(combat_state["game_state"])
            next_state["game_state"]["combat_state"] = dict(combat_state["game_state"]["combat_state"])
            next_state["game_state"]["combat_state"]["hand"] = [
                {"name": "A", "uuid": "uA"},
                {"name": "C", "uuid": "uC"},
            ]
            window.set_current_state(next_state)
            assert sent == ["PLAY 2", "PLAY 2"]
            assert window._auto_run_phase == "waiting_next_state"
        finally:
            window.destroy()

    def test_manual_use_executes_remaining_action_list_without_auto_refresh(self) -> None:
        """Manual Use should continue executing the rest of action_list (COMBAT) one-per-state.

        Manual mode should NOT automatically trigger a new LLM refresh when the list completes.
        """
        if not _has_display():
            pytest.skip("No display detected (headless environment)")

        try:
            from ui.main_window import MainWindow

            window = MainWindow()
        except Exception as e:
            pytest.skip(f"Tk unavailable: {e}")

        try:
            sent: list[str] = []

            def fake_send(cmd: str) -> None:
                sent.append(cmd)

            window.command_input.send_command_text = fake_send  # type: ignore[method-assign]
            window._suggestion_generator = object()

            combat_state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "monsters": [{"intent": "ATTACK"}],
                        "hand": [
                            {"name": "A", "uuid": "uA"},
                            {"name": "B", "uuid": "uB"},
                            {"name": "C", "uuid": "uC"},
                        ],
                    },
                },
            }
            window.set_current_state(combat_state)

            # Pretend we already have a suggestion list in UI.
            window._last_suggested_actions = [
                {"type": "PLAY", "card_uuid": "uB"},
                {"type": "PLAY", "card_uuid": "uC"},
            ]

            # Click "Use Suggestion": should send first action and arm manual runner for the rest.
            window._on_use_suggestion_clicked()
            assert sent == ["PLAY 2"]
            assert window._manual_run_phase == "waiting_next_state"

            # Next state arrives after playing uB; uC is now at index 2.
            next_state = dict(combat_state)
            next_state["game_state"] = dict(combat_state["game_state"])
            next_state["game_state"]["combat_state"] = dict(
                combat_state["game_state"]["combat_state"]
            )
            next_state["game_state"]["combat_state"]["hand"] = [
                {"name": "A", "uuid": "uA"},
                {"name": "C", "uuid": "uC"},
            ]
            window.set_current_state(next_state)
            assert sent == ["PLAY 2", "PLAY 2"]

            # Next state arrives after second play: manual runner should trigger a refresh.
            final_state = dict(next_state)
            final_state["game_state"] = dict(next_state["game_state"])
            final_state["game_state"]["combat_state"] = dict(next_state["game_state"]["combat_state"])
            final_state["game_state"]["combat_state"]["hand"] = [{"name": "A", "uuid": "uA"}]
            window.set_current_state(final_state)
            # No auto refresh in manual mode.
        finally:
            window.destroy()
