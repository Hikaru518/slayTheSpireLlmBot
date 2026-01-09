"""Main window layout skeleton (v0.1).

This module provides the root Tk window and the top-level layout containers.
Concrete UI components are added in later tasks.
"""

from __future__ import annotations

from concurrent.futures import Future
from datetime import datetime
import logging
import time
import tkinter as tk
from tkinter import ttk
from typing import Any

from llm_history import LLMHistory
from replay_controller import ReplayController, ReplayViewState
from ui.command_input import CommandInputView
from ui.llm_panel import LLMPanel, LLMPanelState
from ui.state_view import StateFieldsView, StateView, StatusBarView


logger = logging.getLogger(__name__)


class MainWindow(tk.Tk):
    """Main application window with placeholder layout regions."""

    def __init__(self) -> None:
        super().__init__()

        self.title("Slay the Spire LLM Bot (v0.1)")

        # Root layout: top / middle / bottom
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)  # top
        self.rowconfigure(1, weight=1)  # middle (resizable)
        self.rowconfigure(2, weight=0)  # bottom

        # Top placeholder
        self.top_frame = ttk.Frame(self)
        self.top_frame.grid(row=0, column=0, sticky="nsew")
        self.top_frame.columnconfigure(0, weight=1)

        # Top status bar (T7)
        self.status_bar = StatusBarView(self.top_frame)
        self.status_bar.grid(row=0, column=0, sticky="ew")

        # Middle area split into left/right
        # Use tk.PanedWindow (not ttk.PanedWindow) so we can enforce per-pane minsize.
        self.main_paned = tk.PanedWindow(self, orient=tk.HORIZONTAL)
        self.main_paned.grid(row=1, column=0, sticky="nsew")

        self.left_frame = ttk.Frame(self.main_paned)
        self.right_frame = ttk.Frame(self.main_paned)

        # Give both panes initial weights/sizes; actual sizing can be tuned later.
        # minsize helps prevent panes from collapsing too small (label truncation).
        self.main_paned.add(self.left_frame, minsize=280, stretch="always")
        self.main_paned.add(self.right_frame, minsize=400, stretch="always")

        # Left pane: categorized state fields (T6)
        self.left_frame.columnconfigure(0, weight=1)
        self.left_frame.rowconfigure(0, weight=1)
        self.state_fields_view = StateFieldsView(self.left_frame)
        self.state_fields_view.grid(row=0, column=0, sticky="nsew")

        # Right pane: detail area
        self.right_frame.columnconfigure(0, weight=1)
        self.right_frame.rowconfigure(0, weight=1)

        # v0.3 T7: In-memory parsed result history store (per-run).
        self.llm_history = LLMHistory()

        self.state_view = StateView(
            self.right_frame,
            llm_history=self.llm_history,
        )
        self.state_view.grid(row=0, column=0, sticky="nsew")

        # Bottom placeholder
        self.bottom_frame = ttk.Frame(self)
        self.bottom_frame.grid(row=2, column=0, sticky="nsew")
        self.bottom_frame.columnconfigure(0, weight=1)

        # Bottom LLM suggestion panel (v0.2 T6)
        self.llm_panel = ttk.LabelFrame(
            self.bottom_frame, text="LLM Suggestion", padding=(6, 4)
        )
        self.llm_panel.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 3))
        self.llm_panel.columnconfigure(0, weight=1)

        self._llm_panel = LLMPanel(
            self.llm_panel,
            on_use=self._on_use_suggestion_clicked,
            on_refresh=self._on_refresh_suggestion_clicked,
            on_summarize_deck=self._on_summarize_deck_clicked,
            on_auto_run_toggle=self._on_auto_run_toggled,
            on_configure=self._on_configure_llm_clicked,
        )
        self._llm_panel.grid(row=0, column=0, sticky="ew")

        # Internal state for suggestion generation (set by gui_app.py)
        self._suggestion_generator = None
        self._current_state: dict[str, Any] | None = None
        # v0.4: SuggestionGenerator returns a structured result with action/reason/plan/errors.
        self._suggestion_future: Future[Any] | None = None
        self._deck_summary_future: Future[Any] | None = None
        self._last_suggested_action: str = ""
        # Keep the structured actions for manual Use + auto-run.
        self._last_suggested_actions: list[dict[str, Any]] = []
        self._llm_configure_callback: Any = None

        # Auto-run state machine (GUI-only, runs on Tk main thread)
        self._auto_run_enabled: bool = False
        self._auto_run_phase: str = "idle"  # idle|waiting_suggestion|waiting_deck_summary|waiting_next_state
        self._auto_run_waiting_since: float | None = None
        self._auto_run_timeout_seconds: float = 60.0
        self._state_seq: int = 0
        # Auto-run safety guard: detect potential LLM loops.
        # If the LLM outputs WAIT/STATE actions for 3 consecutive suggestions, stop auto-run.
        self._auto_run_wait_state_streak: int = 0
        # Optional trace recorder (injected by gui_app.py); used for custom auto-run events.
        self._trace_recorder: Any | None = None
        # Execution model: one action per state update (COMBAT may still be queued, but v0.4 defaults to single action).
        self._auto_run_pending_commands: list[dict[str, Any]] = []
        # Deck summary retry (auto-run only): on DECK_SUMMARY error, optionally send STATE then retry once.
        self._auto_run_deck_summary_retry_pending: bool = False
        self._auto_run_deck_summary_retry_used: bool = False

        # Manual multi-step execution (user clicked "Use Suggestion").
        # This mirrors auto-run's "one action per state" behavior, but is only active
        # for the remainder of the most recently-used action_list.
        self._manual_run_phase: str = "idle"  # idle|waiting_next_state
        self._manual_run_pending_actions: list[dict[str, Any]] = []

        # Bottom command input
        self.command_input_frame = ttk.LabelFrame(
            self.bottom_frame, text="Command Input", padding=(6, 6)
        )
        self.command_input_frame.grid(row=1, column=0, sticky="ew", padx=6, pady=(3, 6))
        self.command_input_frame.columnconfigure(0, weight=1)

        self.command_input = CommandInputView(
            self.command_input_frame,
        )
        self.command_input.grid(row=0, column=0, sticky="ew")

        # v0.3 T10: Replay controller + tab wiring (mutual exclusion with auto-run).
        self.replay_controller = ReplayController(
            send_command=self.command_input.send_command_text,
            on_state_changed=self._on_replay_state_changed,
            timeout_seconds=self._auto_run_timeout_seconds,
        )
        try:
            self.state_view.replay_view.set_controller(self.replay_controller)
        except Exception:
            pass

        # Bind u/r/c hotkeys globally; ignore while typing in Command Input Entry.
        # NOTE: Must run after `self.command_input` is created (Tk's __getattr__ would otherwise
        # forward missing attribute lookups into tkapp and crash).
        self._llm_panel.bind_hotkeys(
            self, ignore_if_focus_is=self.command_input.entry_widget
        )

        # Default sash position (make left pane wider initially).
        # Needs to run after geometry is initialized.
        self.after(0, self._set_default_sash)

    def _set_default_sash(self) -> None:
        try:
            # Put the first (and only) sash at ~340px from the left edge.
            # tk.PanedWindow uses sash_place(index, x, y).
            if hasattr(self.main_paned, "sash_place"):
                self.main_paned.sash_place(0, 340, 0)
            else:
                # Fallback for other implementations (e.g., ttk)
                self.main_paned.sashpos(0, 340)  # type: ignore[attr-defined]
        except Exception:
            # If sash isn't ready (or platform differs), ignore.
            pass

    @staticmethod
    def _infer_scene_type_for_history(state: dict[str, Any] | None) -> str:
        """Best-effort scene inference, matching the existing COMBAT inference rule."""
        if not isinstance(state, dict):
            return "UNKNOWN"
        gs = state.get("game_state")
        if not isinstance(gs, dict):
            return "UNKNOWN"
        screen_type = str(gs.get("screen_type", "")).strip().upper()
        if screen_type and screen_type != "NONE":
            return screen_type
        room_phase = str(gs.get("room_phase", "")).strip().upper()
        if room_phase == "COMBAT":
            return "COMBAT"
        return screen_type if screen_type else "UNKNOWN"

    def set_suggestion_generator(self, generator: Any) -> None:
        """Set the suggestion generator instance (called by gui_app.py)."""
        self._suggestion_generator = generator
        if generator is None:
            try:
                self._llm_panel.handle_stream_event("reset", "")
            except Exception:
                pass
            try:
                self._llm_panel.update_action_list([])
            except Exception:
                pass
            self._llm_panel.apply_state(
                LLMPanelState(
                    action=self._last_suggested_action,
                    reason="",
                    status_text="LLM: not configured",
                    status_kind="disabled",
                    can_use=bool(self._last_suggested_action),
                    can_refresh=False,
                    can_configure=True,
                )
            )
        else:
            self._llm_panel.set_status(
                status_text="LLM: ready",
                status_kind="ok",
                can_refresh=True,
                can_use=bool(self._last_suggested_action),
            )

    def set_trace_recorder(self, trace: Any | None) -> None:
        """Set trace recorder for custom UI/auto-run events (best-effort)."""
        self._trace_recorder = trace

    def set_current_state(self, state: dict[str, Any] | None) -> None:
        """Update the current state (called by gui_app.py on state updates)."""
        self._current_state = state
        # Increment state sequence only when we actually receive a state dict.
        if state is not None:
            self._state_seq += 1
        if state is None:
            self._llm_panel.set_status(
                status_text="LLM: waiting for state",
                status_kind="idle",
                can_refresh=False,
                can_use=bool(self._last_suggested_action),
            )
        else:
            # If LLM is configured, refresh becomes available once we have state.
            self._llm_panel.set_status(
                status_text="LLM: ready",
                status_kind=(
                    "ok" if self._suggestion_generator is not None else "disabled"
                ),
                can_refresh=self._suggestion_generator is not None,
                can_use=bool(self._last_suggested_action),
            )

        # Update Deck Summary tab (best-effort, always on Tk main thread).
        try:
            if self._suggestion_generator is not None:
                ds = self._suggestion_generator.get_deck_summary()
                self.state_view.set_deck_summary(ds)
            else:
                self.state_view.set_deck_summary(None)
        except Exception:
            pass

        # Manual multi-step execution progression hooks.
        self._manual_run_on_state_update(state)

        # Auto-run progression hooks.
        self._auto_run_on_state_update(state)

        # Replay progression + live state view update.
        try:
            self.state_view.replay_view.set_live_state(state)
        except Exception:
            pass
        try:
            self.replay_controller.on_live_state_update(state, state_seq=self._state_seq)
        except Exception:
            pass

    def _on_auto_run_toggled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self._auto_run_enabled = enabled
        self._llm_panel.set_auto_run_enabled(enabled)
        # While auto-run is ON, user must not manually send commands.
        try:
            self.command_input.set_enabled(not enabled)
        except Exception:
            pass

        if enabled:
            # Reset state machine and attempt to start immediately if possible.
            self._auto_run_phase = "idle"
            self._auto_run_waiting_since = None
            self._auto_run_pending_commands = []
            self._auto_run_deck_summary_retry_pending = False
            self._auto_run_deck_summary_retry_used = False
            self._auto_run_wait_state_streak = 0
            self._llm_panel.set_status(
                status_text="Auto-run: ON",
                status_kind="ok",
                can_refresh=False,
                can_use=False,
            )
            self._auto_run_on_state_update(self._current_state)
        else:
            # User turned it off: reset state.
            self._auto_run_phase = "idle"
            self._auto_run_waiting_since = None
            self._auto_run_pending_commands = []
            self._auto_run_deck_summary_retry_pending = False
            self._auto_run_deck_summary_retry_used = False
            self._auto_run_wait_state_streak = 0
            # Restore normal panel status based on current state (without synthesizing a new state).
            if self._current_state is None:
                self._llm_panel.set_status(
                    status_text="LLM: waiting for state",
                    status_kind="idle",
                    can_refresh=False,
                    can_use=bool(self._last_suggested_action),
                )
            else:
                self._llm_panel.set_status(
                    status_text="LLM: ready",
                    status_kind=(
                        "ok" if self._suggestion_generator is not None else "disabled"
                    ),
                    can_refresh=self._suggestion_generator is not None,
                    can_use=bool(self._last_suggested_action),
                )

    def _on_replay_state_changed(self, st: ReplayViewState) -> None:
        """Enforce Replay mutual exclusion with auto-run and manual command input."""
        # If replay is active (trace loaded or running/paused), auto-run must be off.
        replay_active = bool(st.run_dir) and st.phase != "IDLE"
        if replay_active and self._auto_run_enabled:
            try:
                self._on_auto_run_toggled(False)
            except Exception:
                pass

        # Running replay locks Command Input to prevent double writes; Pause enables takeover.
        running = st.phase.startswith("RUNNING_")
        paused = st.phase == "PAUSED"
        want_enabled = True
        if running:
            want_enabled = False
        if paused:
            want_enabled = True
        # Auto-run still has precedence if it were enabled (shouldn't happen after forcing off).
        if self._auto_run_enabled:
            want_enabled = False
        try:
            self.command_input.set_enabled(want_enabled)
        except Exception:
            pass

    def _stop_auto_run(self, reason: str) -> None:
        """Stop auto-run programmatically (timeout / not in_game)."""
        if not self._auto_run_enabled:
            return
        self._auto_run_enabled = False
        self._auto_run_phase = "idle"
        self._auto_run_waiting_since = None
        self._auto_run_pending_commands = []
        self._auto_run_deck_summary_retry_pending = False
        self._auto_run_deck_summary_retry_used = False
        self._auto_run_wait_state_streak = 0

        # Best-effort cancel any in-flight generation.
        try:
            if self._suggestion_generator is not None:
                self._suggestion_generator.cancel_inflight()
        except Exception:
            pass

        # Update UI controls.
        try:
            self._llm_panel.set_auto_run_enabled(False)
        except Exception:
            pass
        try:
            self.command_input.set_enabled(True)
        except Exception:
            pass

        # Show stop reason in the panel (user can now manually interact again).
        try:
            self._llm_panel.set_status(
                status_text="Auto-run: OFF",
                status_kind="idle",
                can_refresh=self._suggestion_generator is not None
                and self._current_state is not None,
                can_use=bool(self._last_suggested_action),
                reason=reason,
            )
        except Exception:
            pass

    def _manual_run_on_state_update(self, state: dict[str, Any] | None) -> None:
        """Advance manual (user-initiated) multi-step execution on each new state."""
        if self._manual_run_phase != "waiting_next_state":
            return
        if state is None:
            return
        if state.get("in_game") is not True:
            # Left game; drop pending.
            self._manual_run_phase = "idle"
            self._manual_run_pending_actions = []
            return
        if state.get("ready_for_command") is not True:
            # Still animating/processing previous command.
            return

        # If we left COMBAT, drop remaining steps (manual run does NOT auto-refresh).
        if not self._is_combat_state(state):
            self._manual_run_phase = "idle"
            self._manual_run_pending_actions = []
            # Restore normal panel status.
            self._llm_panel.set_status(
                status_text="LLM: ready",
                status_kind=(
                    "ok" if self._suggestion_generator is not None else "disabled"
                ),
                can_refresh=self._suggestion_generator is not None
                and self._current_state is not None,
                can_use=bool(self._last_suggested_action),
            )
            return

        if not self._manual_run_pending_actions:
            # Completed the list; manual run does NOT auto-refresh.
            self._manual_run_phase = "idle"
            self._llm_panel.set_status(
                status_text="LLM: ready",
                status_kind=(
                    "ok" if self._suggestion_generator is not None else "disabled"
                ),
                can_refresh=self._suggestion_generator is not None
                and self._current_state is not None,
                can_use=bool(self._last_suggested_action),
            )
            return

        act = self._manual_run_pending_actions.pop(0)
        if not isinstance(act, dict):
            return
        if self._current_state is None:
            return
        cmd = self._action_obj_to_command(self._current_state, act)
        if not cmd:
            # Cannot resolve (most likely PLAY uuid not in current hand). Drop the rest (manual run does NOT auto-refresh).
            self._manual_run_phase = "idle"
            self._manual_run_pending_actions = []
            self._llm_panel.set_status(
                status_text="LLM: ready",
                status_kind=(
                    "ok" if self._suggestion_generator is not None else "disabled"
                ),
                can_refresh=self._suggestion_generator is not None
                and self._current_state is not None,
                can_use=bool(self._last_suggested_action),
            )
            return
        try:
            self.command_input.send_command_text(cmd)
            # Stay in waiting_next_state until the next state arrives.
            self._manual_run_phase = "waiting_next_state"
            self._llm_panel.set_status(
                status_text="Manual run: waiting for next state...",
                status_kind="loading",
                can_refresh=False,
                can_use=False,
                action=cmd,
            )
        except Exception:
            logger.exception("Failed to send manual next action")
            self._manual_run_phase = "idle"
            self._manual_run_pending_actions = []

    def _auto_run_on_state_update(self, state: dict[str, Any] | None) -> None:
        """Advance auto-run state machine on each new state."""
        if not self._auto_run_enabled:
            return
        if state is None:
            # Can't do anything without state.
            return

        # Stop immediately if we are not in-game.
        if state.get("in_game") is not True:
            self._stop_auto_run("in_game is false (left game)")
            return

        # If we are waiting for deck summary, do not start normal suggestions.
        if self._auto_run_phase == "waiting_deck_summary":
            return

        # If we were waiting for next state, a new state means the previous command returned.
        # If we still have pending commands (COMBAT action_list), continue executing them
        # one-by-one, but only when ready_for_command is true.
        if self._auto_run_phase == "waiting_next_state":
            self._auto_run_waiting_since = None
            if self._auto_run_pending_commands:
                # Only act when the mod says it is ready for a command.
                if state.get("ready_for_command") is not True:
                    return
                # T5 scope: only multi-command execution in COMBAT; if we left COMBAT, drop the rest.
                if not self._is_combat_state(state):
                    self._auto_run_pending_commands = []
                    self._auto_run_phase = "idle"
                else:
                    self._auto_run_send_next_pending_command()
                    return
            # No pending commands: proceed normally (may trigger a new suggestion).
            self._auto_run_phase = "idle"

        # If already generating, do not start another.
        if self._auto_run_phase == "waiting_suggestion":
            return

        # Only act when the mod says it is ready for a command.
        if state.get("ready_for_command") is not True:
            return

        # Auto-run requires an LLM generator to be configured.
        if self._suggestion_generator is None:
            self._stop_auto_run("LLM not configured (cannot auto-run)")
            return

        # If we previously sent STATE due to a deck summary error, retry DECK_SUMMARY once on the next ready state.
        if self._auto_run_deck_summary_retry_pending:
            started = self._auto_run_start_deck_summary()
            if started:
                self._auto_run_deck_summary_retry_pending = False
                return
            # If we can't start deck summary now, keep waiting for another state.
            return

        # Request a suggestion for the current state.
        self._auto_run_phase = "waiting_suggestion"
        self._on_refresh_suggestion_clicked()

        # If no future was created (trigger skipped), go back to idle and wait for next state.
        if self._suggestion_future is None and self._auto_run_phase == "waiting_suggestion":
            self._auto_run_phase = "idle"

    def _auto_run_start_deck_summary(self) -> bool:
        """Start (or attach to) a deck-summary request and transition auto-run into waiting_deck_summary."""
        if not self._auto_run_enabled:
            return False
        if self._suggestion_generator is None:
            return False
        if self._current_state is None:
            return False
        # If a deck summary request is already in-flight, just wait on it.
        if self._deck_summary_future is not None and not getattr(
            self._deck_summary_future, "done", lambda: True
        )():
            self._auto_run_phase = "waiting_deck_summary"
            return True
        try:
            fut = self._suggestion_generator.request_deck_summary(self._current_state)
        except Exception:
            fut = None
        if fut is None:
            return False
        self._deck_summary_future = fut
        self._auto_run_phase = "waiting_deck_summary"
        self._llm_panel.set_status(
            status_text="Deck summary: generating...",
            status_kind="loading",
            can_refresh=False,
            can_use=False,
            reason="",
        )
        return True

    def _is_combat_state(self, state: dict[str, Any]) -> bool:
        """Best-effort COMBAT scene detection (matches SuggestionGenerator's NONE->COMBAT rule)."""
        game_state = state.get("game_state")
        if not isinstance(game_state, dict):
            return False
        screen_type = str(game_state.get("screen_type", "")).strip().upper()
        if screen_type and screen_type != "NONE":
            return screen_type == "COMBAT"
        room_phase = str(game_state.get("room_phase", "")).strip().upper()
        return room_phase == "COMBAT"

    def _resolve_hand_index_by_uuid(self, state: dict[str, Any], card_uuid: str) -> int | None:
        gs = state.get("game_state")
        if not isinstance(gs, dict):
            return None
        cs = gs.get("combat_state")
        if not isinstance(cs, dict):
            return None
        hand = cs.get("hand")
        if not isinstance(hand, list):
            return None
        u = (card_uuid or "").strip()
        if not u:
            return None
        for i, c in enumerate(hand):
            if not isinstance(c, dict):
                continue
            cu = c.get("uuid")
            if isinstance(cu, str) and cu.strip() == u:
                # Protocol: CardIndex is 1-based; special case 0 means the 10th card.
                idx = i + 1
                return 0 if idx == 10 else idx
        return None

    def _action_obj_to_command(self, state: dict[str, Any], action: dict[str, Any]) -> str | None:
        t = str(action.get("type", "")).strip().upper()
        if t == "PLAY":
            cu = action.get("card_uuid")
            if not isinstance(cu, str) or not cu.strip():
                return None
            idx = self._resolve_hand_index_by_uuid(state, cu)
            if idx is None:
                return None
            ti = action.get("target_index")
            if isinstance(ti, int):
                return f"PLAY {idx} {ti}"
            return f"PLAY {idx}"
        if t == "END":
            return "END"
        if t == "WAIT":
            frames = action.get("frames")
            if isinstance(frames, int):
                return f"WAIT {frames}"
            return "WAIT"
        if t == "CHOOSE":
            if isinstance(action.get("choice_index"), int):
                return f"CHOOSE {int(action['choice_index'])}"
            cn = action.get("choice_name")
            if isinstance(cn, str) and cn.strip():
                return f"CHOOSE {cn.strip()}"
            return None
        if t in ("SKIP", "PROCEED", "CONFIRM", "RETURN", "CANCEL", "LEAVE", "STATE"):
            return t
        if t == "POTION":
            mode = action.get("mode")
            slot = action.get("slot")
            if not isinstance(mode, str) or not isinstance(slot, int):
                return None
            ti = action.get("target_index")
            if isinstance(ti, int):
                return f"POTION {mode.strip()} {slot} {ti}"
            return f"POTION {mode.strip()} {slot}"
        return None

    def _action_obj_to_display_line(
        self, state: dict[str, Any], action: dict[str, Any]
    ) -> str:
        """Best-effort user-friendly action display.

        Prefer a concrete executable command (e.g., PLAY 2 0). If it can't be resolved
        (e.g., PLAY uuid not found in current hand), fall back to a stable representation.
        """
        cmd = self._action_obj_to_command(state, action)
        if isinstance(cmd, str) and cmd.strip():
            return cmd.strip()

        t = str(action.get("type", "")).strip().upper()
        if t == "PLAY":
            cu = action.get("card_uuid")
            ti = action.get("target_index")
            if isinstance(cu, str) and cu.strip():
                if isinstance(ti, int):
                    return f"PLAY_UUID {cu.strip()} {ti}"
                return f"PLAY_UUID {cu.strip()}"
            return "PLAY_UUID <missing>"
        if t == "POTION":
            mode = action.get("mode")
            slot = action.get("slot")
            ti = action.get("target_index")
            if isinstance(mode, str) and isinstance(slot, int):
                if isinstance(ti, int):
                    return f"POTION {mode.strip()} {slot} {ti}"
                return f"POTION {mode.strip()} {slot}"
            return "POTION <invalid>"
        if t == "WAIT":
            frames = action.get("frames")
            if isinstance(frames, int):
                return f"WAIT {frames}"
            return "WAIT"
        if t == "CHOOSE":
            if isinstance(action.get("choice_index"), int):
                return f"CHOOSE {int(action['choice_index'])}"
            cn = action.get("choice_name")
            if isinstance(cn, str) and cn.strip():
                return f"CHOOSE {cn.strip()}"
            return "CHOOSE <missing>"
        if t in (
            "END",
            "SKIP",
            "PROCEED",
            "CONFIRM",
            "RETURN",
            "CANCEL",
            "LEAVE",
            "STATE",
        ):
            return t
        return t or "<missing type>"

    def _auto_run_send_next_pending_command(self) -> None:
        """Resolve+send the next queued action and transition back to waiting_next_state."""
        if not self._auto_run_pending_commands:
            return
        act = self._auto_run_pending_commands.pop(0)
        if not isinstance(act, dict):
            return
        if self._current_state is None:
            return
        cmd = self._action_obj_to_command(self._current_state, act)
        if not cmd:
            # Cannot resolve (most likely PLAY uuid not in current hand). Drop queue and re-plan.
            self._auto_run_pending_commands = []
            self._auto_run_phase = "idle"
            # Try to re-trigger suggestion immediately if still in a valid state.
            self._auto_run_on_state_update(self._current_state)
            return
        try:
            self.command_input.send_command_text(cmd)
            self._auto_run_phase = "waiting_next_state"
            self._auto_run_waiting_since = time.time()
            self._llm_panel.set_status(
                status_text="Auto-run: waiting for next state...",
                status_kind="loading",
                can_refresh=False,
                can_use=False,
                action=cmd,
            )
        except Exception as e:
            self._stop_auto_run(f"Failed to send command: {e}")

    def set_llm_configure_callback(self, callback: Any) -> None:
        """Set callback invoked when user clicks Configure LLM..."""
        self._llm_configure_callback = callback

    def _on_refresh_suggestion_clicked(self) -> None:
        """Handle Refresh Suggestion button click."""
        if self._suggestion_generator is None:
            self._llm_panel.set_status(
                status_text="LLM: not configured",
                status_kind="disabled",
                can_refresh=False,
                can_use=bool(self._last_suggested_action),
            )
            return

        if self._current_state is None:
            self._llm_panel.set_status(
                status_text="LLM: waiting for state",
                status_kind="idle",
                can_refresh=False,
                can_use=bool(self._last_suggested_action),
            )
            return

        # Clear previous stream output immediately on user-triggered refresh.
        try:
            self._llm_panel.handle_stream_event("reset", "")
        except Exception:
            pass
        try:
            self._llm_panel.update_action_list([])
        except Exception:
            pass

        # Render prompt synchronously and display it in the tab
        try:
            prompt = self._suggestion_generator.render_prompt(self._current_state)
            if prompt is not None:
                self.state_view.set_prompt(prompt)
        except Exception as e:
            logger.exception("Failed to render prompt for display")
            self.state_view.set_prompt(f"Error rendering prompt: {e}")

        # Request suggestion asynchronously
        try:
            maybe = self._suggestion_generator.request_suggestion(self._current_state)
            if maybe is not None:
                self._suggestion_future = maybe
                self._llm_panel.set_status(
                    status_text="LLM: generating...",
                    status_kind="loading",
                    can_refresh=False,
                    can_use=False,
                    reason="",
                )
            else:
                # Determine if this was an intent validation failure (T6)
                is_intent_fail = False
                if self._suggestion_generator is not None:
                    try:
                        is_intent_fail = (
                            self._suggestion_generator.get_intent_validation_failed()
                        )
                    except Exception:
                        pass

                # Auto-run: if request_suggestion returned None because intent validation failed,
                # do NOT start deck summary; wait for the STATE retry + next state instead.
                if self._auto_run_enabled and self._auto_run_phase == "waiting_suggestion" and is_intent_fail:
                    self._llm_panel.set_status(
                        status_text="Auto-run: waiting for fresh state...",
                        status_kind="loading",
                        can_refresh=False,
                        can_use=False,
                        reason="Intent validation failed (debug/invalid). Retrying STATE...",
                    )
                    return

                # Auto-run special case: deck_summary gating returns None (no future).
                # Only attempt this if we are NOT in the intent-fail retry path.
                if (
                    self._auto_run_enabled
                    and self._auto_run_phase == "waiting_suggestion"
                    and (not is_intent_fail)
                    and self._auto_run_start_deck_summary()
                ):
                    return

                status_kind = "idle"
                status_text = "LLM: skipped"
                can_refresh = True
                reason = "Trigger conditions not met."

                if is_intent_fail:
                    # Manual mode: show as an error and disable refresh (we already sent STATE).
                    status_text = "LLM: waiting for fresh state..."
                    status_kind = "error"
                    can_refresh = False
                    reason = "Intent validation failed (debug/invalid). Retrying STATE..."

                self._llm_panel.set_status(
                    status_text=status_text,
                    status_kind=status_kind,
                    can_refresh=can_refresh,
                    can_use=bool(self._last_suggested_action),
                    reason=reason,
                )
        except Exception as e:
            self._llm_panel.set_status(
                status_text="LLM: error",
                status_kind="error",
                can_refresh=True,
                can_use=bool(self._last_suggested_action),
                reason=str(e),
            )

    def poll_suggestion_future(self) -> None:
        """Check if suggestion future is done and update UI (called periodically)."""
        # Dedicated deck summary requests (manual button).
        if self._deck_summary_future is not None:
            if getattr(self._deck_summary_future, "done", lambda: False)():
                try:
                    result = self._deck_summary_future.result(timeout=0)
                    ds = getattr(result, "deck_summary", "")
                    errors = getattr(result, "errors", None)
                    if errors:
                        handled_by_autorun = False
                        # Auto-run: try STATE refresh + retry once, instead of getting stuck.
                        if self._auto_run_enabled and self._auto_run_phase == "waiting_deck_summary":
                            if not self._auto_run_deck_summary_retry_used:
                                self._auto_run_deck_summary_retry_used = True
                                sent_state = False
                                try:
                                    if (
                                        self._current_state is not None
                                        and self._current_state.get("ready_for_command") is True
                                    ):
                                        available = self._current_state.get("available_commands")
                                        allowed = (
                                            [x.lower().strip() for x in available if isinstance(x, str)]
                                            if isinstance(available, list)
                                            else []
                                        )
                                        if "state" in allowed:
                                            self.command_input.send_command_text("STATE")
                                            sent_state = True
                                except Exception:
                                    sent_state = False

                                if sent_state:
                                    self._auto_run_deck_summary_retry_pending = True
                                    self._auto_run_phase = "waiting_next_state"
                                    self._auto_run_waiting_since = time.time()
                                    self._llm_panel.set_status(
                                        status_text="Auto-run: waiting for next state...",
                                        status_kind="loading",
                                        can_refresh=False,
                                        can_use=False,
                                        action="STATE",
                                        reason="Deck summary failed; sent STATE to refresh deck then retrying...",
                                    )
                                    handled_by_autorun = True

                            # If we can't retry (or already retried), stop auto-run and surface errors.
                            if not handled_by_autorun:
                                try:
                                    err_lines = "\n".join([f"- {e}" for e in errors if e])
                                except Exception:
                                    err_lines = ""
                                self._stop_auto_run(
                                    "Deck summary failed and retry was not possible.\n"
                                    + (err_lines or "")
                                )
                                handled_by_autorun = True

                        if handled_by_autorun:
                            # Auto-run handled the error path (STATE retry or stop). Do not show generic error UI here.
                            pass
                        else:
                            reason = "DECK_SUMMARY_ERROR:\n" + "\n".join(
                                [f"- {e}" for e in errors if e]
                            )
                            self.update_llm_suggestion("", reason, can_use=False, action_list_lines=[])
                            self._llm_panel.set_status(
                                status_text="Deck summary: error",
                                status_kind="error",
                                can_refresh=self._suggestion_generator is not None
                                and self._current_state is not None,
                                can_use=False,
                            )
                            try:
                                self.state_view.set_deck_summary(None)
                            except Exception:
                                pass
                    else:
                        rendered_ds = self._format_deck_summary_for_display(ds)
                        reason = ("Deck summary updated:\n\n" + rendered_ds).strip()
                        self.update_llm_suggestion("", reason, can_use=False, action_list_lines=[])
                        self._llm_panel.set_status(
                            status_text="Deck summary: updated",
                            status_kind="ok",
                            can_refresh=self._suggestion_generator is not None
                            and self._current_state is not None,
                            can_use=False,
                        )
                        try:
                            self.state_view.set_deck_summary(rendered_ds)
                        except Exception:
                            pass
                        # Auto-run: after deck summary is updated, immediately resume normal suggestion generation.
                        if self._auto_run_enabled and self._auto_run_phase == "waiting_deck_summary":
                            self._auto_run_phase = "idle"
                            self._auto_run_on_state_update(self._current_state)
                except Exception as e:
                    self.update_llm_suggestion("", f"Deck summary error: {e}", can_use=False, action_list_lines=[])
                finally:
                    self._deck_summary_future = None

        if self._suggestion_future is not None:
            if getattr(self._suggestion_future, "done", lambda: False)():
                try:
                    result = self._suggestion_future.result(timeout=0)

                    # v0.4: SuggestionGenerator returns a structured result:
                    #   {"action": {...}, "reason": "...", "plan": "..."} (strict JSON)
                    action = getattr(result, "action", None)
                    errors = getattr(result, "errors", None)
                    reason = getattr(result, "reason", "")
                    plan = getattr(result, "plan", "")

                    acts: list[dict[str, Any]] = []
                    if isinstance(action, dict) and action:
                        acts = [dict(action)]

                    # v0.3 display: "current action" should be the concrete next command when possible.
                    current_action_display = ""
                    can_use = False
                    action_list_lines: list[str] = []

                    # If parse/validation errors exist, disable Use/Auto-run execution.
                    has_errors = bool(errors) and isinstance(errors, list)
                    if has_errors:
                        self._last_suggested_actions = []
                        current_action_display = ""
                        can_use = False
                        # Include errors in reason for visibility (panel is parsed-only in v0.3 T4 scope).
                        try:
                            err_lines = "\n".join([f"- {e}" for e in errors if e])
                        except Exception:
                            err_lines = ""
                        if err_lines:
                            reason = (reason or "").strip()
                            reason = (reason + "\n\nPARSE_ERROR:\n" + err_lines).strip()

                    # Keep structured actions for manual Use + auto-run.
                    if acts and all(isinstance(x, dict) for x in acts):
                        self._last_suggested_actions = list(acts)
                    else:
                        self._last_suggested_actions = []

                    # Build UI display values from the structured actions.
                    if self._current_state is not None and self._last_suggested_actions:
                        first = self._last_suggested_actions[0]
                        if isinstance(first, dict):
                            current_action_display = self._action_obj_to_display_line(
                                self._current_state, first
                            )
                            can_use = bool(
                                self._action_obj_to_command(self._current_state, first)
                            )
                        action_list_lines = [
                            f"{i+1}. {self._action_obj_to_display_line(self._current_state, a)}"
                            for i, a in enumerate(self._last_suggested_actions)
                            if isinstance(a, dict)
                        ]

                    # Show plan in the panel (keep original fields in history payload).
                    display_reason = str(reason or "").strip()
                    display_plan = str(plan or "").strip()
                    if display_plan:
                        display_reason = (display_reason + "\n\nPLAN:\n" + display_plan).strip()

                    self.update_llm_suggestion(
                        current_action_display,
                        display_reason,
                        can_use=can_use,
                        action_list_lines=action_list_lines,
                    )

                    # v0.3 T7: Append parsed-only result to in-memory history for browsing.
                    try:
                        mem = getattr(result, "memory", None)
                        payload = {
                            "format": getattr(result, "format", "action_plan_v0_4_obj"),
                            "action": dict(action) if isinstance(action, dict) else {},
                            "reason": str(reason or ""),
                            "plan": str(plan or ""),
                            "errors": list(errors) if isinstance(errors, list) else [],
                            "memory": dict(mem) if isinstance(mem, dict) else None,
                        }
                        self.llm_history.add_record(
                            timestamp=datetime.now(),
                            scene=self._infer_scene_type_for_history(self._current_state),
                            payload=payload,
                        )
                        try:
                            self.state_view.llm_history_view.refresh()
                        except Exception:
                            pass
                    except Exception:
                        # History is best-effort and must not break UI flow.
                        pass

                    # Auto-run: when suggestion completes, send it automatically.
                    if (
                        self._auto_run_enabled
                        and self._auto_run_phase == "waiting_suggestion"
                    ):
                        if has_errors:
                            self._auto_run_phase = "idle"
                        else:
                            # T5: In COMBAT, execute the full action_list as a queue.
                            is_combat = (
                                self._current_state is not None
                                and self._is_combat_state(self._current_state)
                            )
                            if not acts:
                                self._auto_run_phase = "idle"
                                self._auto_run_wait_state_streak = 0
                            else:
                                # Auto-run loop guard: if LLM repeatedly outputs WAIT/STATE,
                                # assume it is stuck and stop auto-run.
                                try:
                                    has_wait_or_state = any(
                                        str(a.get("type", "")).strip().upper() in ("WAIT", "STATE")
                                        for a in acts
                                        if isinstance(a, dict)
                                    )
                                except Exception:
                                    has_wait_or_state = False

                                if has_wait_or_state:
                                    self._auto_run_wait_state_streak += 1
                                else:
                                    self._auto_run_wait_state_streak = 0

                                if self._auto_run_wait_state_streak >= 3:
                                    scene = self._infer_scene_type_for_history(self._current_state)
                                    plan_id = getattr(result, "plan_id", None)
                                    msg = (
                                        "Auto-run stopped: detected potential LLM infinite loop. "
                                        "LLM output contained WAIT/STATE actions for 3 consecutive suggestions."
                                    )
                                    logger.error(
                                        "%s scene=%s plan_id=%s streak=%d",
                                        msg,
                                        scene,
                                        plan_id,
                                        self._auto_run_wait_state_streak,
                                    )
                                    # Trace event (best-effort).
                                    try:
                                        tr = self._trace_recorder
                                        if tr is not None:
                                            tr.record_event(
                                                type="autorun_stuck_detected",
                                                scene=scene,
                                                plan_id=str(plan_id) if isinstance(plan_id, str) else None,
                                                payload={
                                                    "streak": self._auto_run_wait_state_streak,
                                                    "kinds": ["WAIT", "STATE"],
                                                    "message": msg,
                                                },
                                            )
                                    except Exception:
                                        pass

                                    # Stop auto-run and surface as an error in UI.
                                    self._stop_auto_run(msg)
                                    try:
                                        self._llm_panel.set_status(
                                            status_text="Auto-run: ERROR (stuck detected)",
                                            status_kind="error",
                                            can_refresh=self._suggestion_generator is not None
                                            and self._current_state is not None,
                                            can_use=bool(self._last_suggested_action),
                                            reason=msg,
                                        )
                                    except Exception:
                                        pass
                                    return
                                if is_combat:
                                    self._auto_run_pending_commands = list(acts)
                                    self._auto_run_send_next_pending_command()
                                else:
                                    # Non-COMBAT: send only the first action.
                                    self._auto_run_pending_commands = []
                                    if self._current_state is None:
                                        self._auto_run_phase = "idle"
                                        return
                                    cmd = self._action_obj_to_command(
                                        self._current_state, acts[0]
                                    )
                                    if not cmd:
                                        self._auto_run_phase = "idle"
                                        return
                                    self._auto_run_pending_commands = []
                                    try:
                                        self.command_input.send_command_text(cmd)
                                        self._auto_run_phase = "waiting_next_state"
                                        self._auto_run_waiting_since = time.time()
                                        self._llm_panel.set_status(
                                            status_text="Auto-run: waiting for next state...",
                                            status_kind="loading",
                                            can_refresh=False,
                                            can_use=False,
                                            action=cmd,
                                        )
                                    except Exception as e:
                                        self._stop_auto_run(
                                            f"Failed to send command: {e}"
                                        )
                except Exception as e:
                    if self._auto_run_enabled:
                        self._stop_auto_run(f"LLM error: {e}")
                    else:
                        self._llm_panel.set_status(
                            status_text="LLM: error",
                            status_kind="error",
                            can_refresh=True,
                            can_use=bool(self._last_suggested_action),
                            reason=str(e),
                        )
                finally:
                    self._suggestion_future = None
                    # If auto-run is active, do not override its status text/flow here.
                    if not self._auto_run_enabled:
                        # Re-enable refresh if configured + has state.
                        can_refresh = (
                            self._suggestion_generator is not None
                            and self._current_state is not None
                        )
                        self._llm_panel.set_status(
                            status_text=(
                                "LLM: ready"
                                if self._suggestion_generator is not None
                                else "LLM: not configured"
                            ),
                            status_kind=(
                                "ok"
                                if self._suggestion_generator is not None
                                else "disabled"
                            ),
                            can_refresh=can_refresh,
                            can_use=bool(self._last_suggested_action),
                        )

        # Auto-run: check post-command state timeout.
        if self._auto_run_enabled and self._auto_run_phase == "waiting_next_state":
            since = self._auto_run_waiting_since
            if (
                since is not None
                and (time.time() - since) > self._auto_run_timeout_seconds
            ):
                self._stop_auto_run(
                    f"Timed out waiting for next state ({self._auto_run_timeout_seconds:.0f}s)"
                )

    def update_llm_suggestion(
        self,
        action: str,
        reason: str,
        *,
        can_use: bool | None = None,
        action_list_lines: list[str] | None = None,
    ) -> None:
        """Update the LLM suggestion placeholder (call on the Tk main thread)."""
        self._last_suggested_action = (action or "").strip()
        self._llm_panel.update_suggestion(
            action,
            reason,
            can_use=can_use,
            action_list_lines=action_list_lines,
        )

    @staticmethod
    def _format_deck_summary_for_display(deck_summary: Any) -> str:
        """Best-effort formatting for deck_summary object (for UI display)."""
        if isinstance(deck_summary, dict):
            summary = deck_summary.get("summary")
            key_cards = deck_summary.get("key_cards")
            archetype = deck_summary.get("archetype")
            if isinstance(summary, str) and summary.strip():
                lines = [summary.strip()]
                if isinstance(key_cards, list):
                    cards = [
                        str(x).strip()
                        for x in key_cards
                        if isinstance(x, str) and str(x).strip()
                    ]
                    if cards:
                        lines.append("")
                        lines.append("key_cards: " + ", ".join(cards[:5]))
                if isinstance(archetype, str) and archetype.strip():
                    lines.append("")
                    lines.append("archetype: " + archetype.strip())
                return "\n".join(lines).strip() + "\n"
        # Fallback.
        return (str(deck_summary) if deck_summary is not None else "").strip() + "\n"

    def _on_use_suggestion_clicked(self) -> None:
        """Send the last suggested action via protocol transport."""
        if self._current_state is None:
            return
        if not self._last_suggested_actions:
            return
        first = self._last_suggested_actions[0]
        if not isinstance(first, dict):
            return
        cmd = self._action_obj_to_command(self._current_state, first)
        if not cmd:
            return
        try:
            # Reuse command input's history + file logging path.
            self.command_input.send_command_text(cmd)
            # Manual multi-step execution: if in COMBAT and we have more actions, keep going
            # one-per-state (same safety model as auto-run).
            if self._is_combat_state(self._current_state) and len(self._last_suggested_actions) > 1:
                rest = [
                    a
                    for a in self._last_suggested_actions[1:]
                    if isinstance(a, dict)
                ]
                self._manual_run_pending_actions = rest
                self._manual_run_phase = "waiting_next_state"
                self._llm_panel.set_status(
                    status_text="Manual run: waiting for next state...",
                    status_kind="loading",
                    can_refresh=False,
                    can_use=False,
                    action=cmd,
                )
        except Exception:
            logger.exception("Failed to send suggested action")

    def _on_summarize_deck_clicked(self) -> None:
        """Trigger a dedicated deck_summary request (no action execution)."""
        if self._suggestion_generator is None:
            self._llm_panel.set_status(
                status_text="Deck summary: not configured",
                status_kind="disabled",
                can_refresh=False,
                can_use=False,
            )
            return
        if self._current_state is None:
            self._llm_panel.set_status(
                status_text="Deck summary: waiting for state",
                status_kind="idle",
                can_refresh=False,
                can_use=False,
            )
            return

        # Render DECK_SUMMARY prompt synchronously for display (best-effort).
        try:
            prompt = self._suggestion_generator.render_deck_summary_prompt(self._current_state)
            if prompt is not None:
                self.state_view.set_prompt(prompt)
        except Exception:
            pass

        try:
            fut = self._suggestion_generator.request_deck_summary(self._current_state)
            if fut is None:
                self._llm_panel.set_status(
                    status_text="Deck summary: unavailable",
                    status_kind="idle",
                    can_refresh=True,
                    can_use=False,
                    reason="No deck found in current state.",
                )
                return
            self._deck_summary_future = fut
            self._llm_panel.set_status(
                status_text="Deck summary: generating...",
                status_kind="loading",
                can_refresh=False,
                can_use=False,
                reason="",
            )
        except Exception as e:
            self._llm_panel.set_status(
                status_text="Deck summary: error",
                status_kind="error",
                can_refresh=True,
                can_use=False,
                reason=str(e),
            )

    def _on_configure_llm_clicked(self) -> None:
        cb = self._llm_configure_callback
        if cb is None:
            return
        try:
            cb()
        except Exception:
            logger.exception("Failed to open LLM config dialog")


__all__ = ["MainWindow"]
