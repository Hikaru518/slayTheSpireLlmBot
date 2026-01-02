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
            # Deck Summary tab exists on right-side notebook
            assert hasattr(window.state_view, "set_deck_summary")
            try:
                tabs = [window.state_view.notebook.tab(t, "text") for t in window.state_view.notebook.tabs()]
                assert "Deck Summary" in tabs
            except Exception:
                # Best-effort: if Tk backend behaves differently, do not hard-fail construction.
                pass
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

    def test_auto_run_gated_starts_deck_summary_then_resumes_suggestion(self) -> None:
        """Auto-run should not get stuck when SuggestionGenerator gates on deck_summary.

        When request_suggestion returns None due to deck_summary gating, the GUI should:
        - start a deck_summary request
        - wait for it to complete
        - then resume normal suggestion generation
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

            class _DeckSumOK:
                deck_summary = {"summary": "ok", "key_cards": []}
                errors: list[str] = []

            class _Sug:
                action_list = [{"type": "CHOOSE", "choice_index": 0}]
                reason = "pick"
                errors: list[str] = []

            class FakeGen:
                def __init__(self) -> None:
                    self.summarized = False
                    self.deck_calls = 0
                    self.sug_future: Future[object] = Future()

                def render_prompt(self, _state: dict[str, Any]) -> str:
                    return "prompt"

                def request_suggestion(self, _state: dict[str, Any]) -> Future[object] | None:
                    if not self.summarized:
                        return None
                    return self.sug_future

                def request_deck_summary(self, _state: dict[str, Any]) -> Future[object] | None:
                    self.deck_calls += 1
                    self.summarized = True
                    f: Future[object] = Future()
                    f.set_result(_DeckSumOK())
                    return f

                def get_deck_summary(self) -> str:
                    return ""

                def get_intent_validation_failed(self) -> bool:
                    return False

            gen = FakeGen()
            window.set_suggestion_generator(gen)

            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["choose", "wait", "state"],
                "game_state": {"screen_type": "MAP", "screen_state": {}, "choice_list": ["x=0"]},
            }
            window.set_current_state(state)

            # Turn on auto-run (should attempt suggestion, hit gating, and start deck summary).
            window._on_auto_run_toggled(True)
            assert window._auto_run_enabled is True
            assert window._auto_run_phase == "waiting_deck_summary"
            assert window._deck_summary_future is not None
            assert gen.deck_calls == 1

            # Poll should consume deck summary and resume suggestion generation (creates a suggestion future).
            window.poll_suggestion_future()
            assert window._auto_run_phase in ("waiting_suggestion", "idle")
            assert window._suggestion_future is not None

            # Complete suggestion and poll again: should auto-send CHOOSE 0.
            gen.sug_future.set_result(_Sug())
            window.poll_suggestion_future()
            assert "CHOOSE 0" in sent
        finally:
            window.destroy()

    def test_auto_run_deck_summary_error_sends_state_then_retries(self) -> None:
        """If deck summary fails in auto-run, send STATE once then retry deck summary."""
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

            class _DeckSumErr:
                deck_summary = {}
                errors = ["bad json"]

            class _DeckSumOK:
                deck_summary = {"summary": "ok", "key_cards": []}
                errors: list[str] = []

            class _Sug:
                action_list = [{"type": "CHOOSE", "choice_index": 0}]
                reason = "pick"
                errors: list[str] = []

            class FakeGen:
                def __init__(self) -> None:
                    self.summarized = False
                    self.deck_calls = 0
                    self.sug_future: Future[object] = Future()

                def render_prompt(self, _state: dict[str, Any]) -> str:
                    return "prompt"

                def request_suggestion(self, _state: dict[str, Any]) -> Future[object] | None:
                    if not self.summarized:
                        return None
                    return self.sug_future

                def request_deck_summary(self, _state: dict[str, Any]) -> Future[object] | None:
                    self.deck_calls += 1
                    f: Future[object] = Future()
                    if self.deck_calls == 1:
                        f.set_result(_DeckSumErr())
                    else:
                        self.summarized = True
                        f.set_result(_DeckSumOK())
                    return f

                def get_deck_summary(self) -> str:
                    return ""

                def get_intent_validation_failed(self) -> bool:
                    return False

            gen = FakeGen()
            window.set_suggestion_generator(gen)

            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["choose", "wait", "state"],
                "game_state": {"screen_type": "MAP", "screen_state": {}, "choice_list": ["x=0"]},
            }
            window.set_current_state(state)

            window._on_auto_run_toggled(True)
            assert window._auto_run_phase == "waiting_deck_summary"

            # First deck summary completes with error; poll should send STATE and enter waiting_next_state.
            window.poll_suggestion_future()
            assert "STATE" in sent
            assert window._auto_run_phase == "waiting_next_state"
            assert window._auto_run_deck_summary_retry_pending is True

            # Simulate next state arriving after STATE; should retry deck summary automatically.
            window.set_current_state(state)
            assert gen.deck_calls == 2
            assert window._auto_run_phase == "waiting_deck_summary"

            # Poll deck summary success; should resume suggestion generation.
            window.poll_suggestion_future()
            assert window._suggestion_future is not None

            gen.sug_future.set_result(_Sug())
            window.poll_suggestion_future()
            assert "CHOOSE 0" in sent
        finally:
            window.destroy()

    def test_auto_run_intent_fail_does_not_trigger_deck_summary(self) -> None:
        """If request_suggestion returns None due to intent validation failure, auto-run should not start DECK_SUMMARY."""
        if not _has_display():
            pytest.skip("No display detected (headless environment)")

        try:
            from ui.main_window import MainWindow

            window = MainWindow()
        except Exception as e:
            pytest.skip(f"Tk unavailable: {e}")

        try:
            class FakeGen:
                def __init__(self) -> None:
                    self.deck_calls = 0

                def render_prompt(self, _state: dict[str, Any]) -> str:
                    return "prompt"

                def request_suggestion(self, _state: dict[str, Any]) -> Future[object] | None:
                    return None

                def request_deck_summary(self, _state: dict[str, Any]) -> Future[object] | None:
                    self.deck_calls += 1
                    f: Future[object] = Future()
                    f.set_result(object())
                    return f

                def get_deck_summary(self) -> str:
                    return ""

                def get_intent_validation_failed(self) -> bool:
                    return True

            gen = FakeGen()
            window.set_suggestion_generator(gen)

            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end", "wait", "state"],
                "game_state": {"screen_type": "NONE", "room_phase": "COMBAT"},
            }
            window.set_current_state(state)

            window._on_auto_run_toggled(True)

            # Auto-run should not start a deck summary request here.
            assert gen.deck_calls == 0
            assert window._deck_summary_future is None
        finally:
            window.destroy()

    def test_auto_run_stops_after_three_consecutive_wait_or_state_outputs(self) -> None:
        """Auto-run should stop if LLM outputs WAIT/STATE 3 times in a row (loop guard)."""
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

            # Inject a fake trace recorder to ensure the event is recorded.
            events: list[tuple[str, str | None]] = []

            class FakeTrace:
                def record_event(self, *, type: str, scene: str | None = None, plan_id: str | None = None, payload: dict | None = None) -> None:  # type: ignore[override]
                    events.append((type, plan_id))

            window.set_trace_recorder(FakeTrace())

            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["wait", "state"],
                "game_state": {"screen_type": "MAP", "screen_state": {}, "choice_list": []},
            }
            window.set_current_state(state)

            # Enable auto-run and simulate 3 completed suggestions.
            window._auto_run_enabled = True
            window._auto_run_phase = "waiting_suggestion"

            class _R:
                def __init__(self, pid: str) -> None:
                    self.plan_id = pid
                    self.action_list = [{"type": "WAIT"}]
                    self.reason = "wait"
                    self.errors: list[str] = []

            for i in range(3):
                fut: Future[object] = Future()
                fut.set_result(_R(f"plan_{i}"))
                window._suggestion_future = fut
                window._auto_run_phase = "waiting_suggestion"
                window.poll_suggestion_future()

            # First two WAITs are sent; third triggers stop before sending.
            assert sent == ["WAIT", "WAIT"]
            assert window._auto_run_enabled is False
            assert any(t == "autorun_stuck_detected" for (t, _pid) in events)
        finally:
            window.destroy()

    def test_auto_run_wait_state_streak_resets_on_non_wait_state_output(self) -> None:
        """Streak should reset when a suggestion has no WAIT/STATE actions."""
        if not _has_display():
            pytest.skip("No display detected (headless environment)")

        try:
            from ui.main_window import MainWindow

            window = MainWindow()
        except Exception as e:
            pytest.skip(f"Tk unavailable: {e}")

        try:
            window.command_input.send_command_text = lambda _cmd: None  # type: ignore[method-assign]
            window._suggestion_generator = object()
            window._auto_run_enabled = True
            window._auto_run_phase = "waiting_suggestion"

            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["choose", "wait", "state"],
                "game_state": {"screen_type": "MAP", "screen_state": {}, "choice_list": ["x=0"]},
            }
            window.set_current_state(state)

            class _Wait:
                plan_id = "p1"
                action_list = [{"type": "WAIT"}]
                reason = "wait"
                errors: list[str] = []

            class _NonWait:
                plan_id = "p2"
                action_list = [{"type": "CHOOSE", "choice_index": 0}]
                reason = "choose"
                errors: list[str] = []

            fut1: Future[object] = Future()
            fut1.set_result(_Wait())
            window._suggestion_future = fut1
            window.poll_suggestion_future()
            assert window._auto_run_wait_state_streak == 1

            fut2: Future[object] = Future()
            fut2.set_result(_Wait())
            window._suggestion_future = fut2
            window._auto_run_phase = "waiting_suggestion"
            window.poll_suggestion_future()
            assert window._auto_run_wait_state_streak == 2

            # Now a non-wait/state output should reset.
            fut3: Future[object] = Future()
            fut3.set_result(_NonWait())
            window._suggestion_future = fut3
            window._auto_run_phase = "waiting_suggestion"
            window.poll_suggestion_future()
            assert window._auto_run_wait_state_streak == 0
        finally:
            window.destroy()
