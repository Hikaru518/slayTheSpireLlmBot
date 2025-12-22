"""Main window layout skeleton (v0.1).

This module provides the root Tk window and the top-level layout containers.
Concrete UI components are added in later tasks.
"""

from __future__ import annotations

from concurrent.futures import Future
import logging
import tkinter as tk
from tkinter import ttk
from typing import Any

from command_history import CommandHistory
from ui.command_input import CommandInputView
from ui.state_view import StateFieldsView, StateView, StatusBarView


logger = logging.getLogger(__name__)


class MainWindow(tk.Tk):
    """Main application window with placeholder layout regions."""

    def __init__(self, *, command_history: CommandHistory | None = None) -> None:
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

        # Shared command history store (used by input + right-side tab)
        self.command_history = command_history or CommandHistory()

        self.state_view = StateView(
            self.right_frame, command_history=self.command_history
        )
        self.state_view.grid(row=0, column=0, sticky="nsew")

        # Bottom placeholder
        self.bottom_frame = ttk.Frame(self)
        self.bottom_frame.grid(row=2, column=0, sticky="nsew")
        self.bottom_frame.columnconfigure(0, weight=1)

        # Bottom LLM suggestion placeholder (T12)
        self.llm_suggestion_frame = ttk.LabelFrame(
            self.bottom_frame, text="LLM Suggestion", padding=(6, 4)
        )
        self.llm_suggestion_frame.grid(
            row=0, column=0, sticky="ew", padx=6, pady=(6, 3)
        )
        self.llm_suggestion_frame.columnconfigure(0, weight=1)

        # Query button row
        self._llm_query_button = ttk.Button(
            self.llm_suggestion_frame,
            text="Query LLM",
            command=self._on_query_llm_clicked,
        )
        self._llm_query_button.grid(row=0, column=0, sticky="w", pady=(0, 4))

        self._llm_action_label = ttk.Label(
            self.llm_suggestion_frame, text="Suggested action: (TBD)"
        )
        self._llm_action_label.grid(row=1, column=0, sticky="w")

        self._llm_reason_label = ttk.Label(
            self.llm_suggestion_frame, text="Reason: (TBD)"
        )
        self._llm_reason_label.grid(row=2, column=0, sticky="w")

        # Internal state for suggestion generation (set by gui_app.py)
        self._suggestion_generator = None
        self._current_state: dict[str, Any] | None = None
        self._suggestion_future = None

        # Bottom command input
        self.command_input_frame = ttk.LabelFrame(
            self.bottom_frame, text="Command Input", padding=(6, 6)
        )
        self.command_input_frame.grid(row=1, column=0, sticky="ew", padx=6, pady=(3, 6))
        self.command_input_frame.columnconfigure(0, weight=1)

        self.command_input = CommandInputView(
            self.command_input_frame,
            history=self.command_history,
            on_history_updated=self._on_history_updated,
        )
        self.command_input.grid(row=0, column=0, sticky="ew")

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

    def _on_history_updated(self) -> None:
        # Refresh right-side tab view (Tk main thread).
        try:
            self.state_view.command_history_view.refresh()
        except Exception:
            # Swallow to avoid breaking command send UX.
            pass

    def set_suggestion_generator(self, generator: Any) -> None:
        """Set the suggestion generator instance (called by gui_app.py)."""
        self._suggestion_generator = generator

    def set_current_state(self, state: dict[str, Any] | None) -> None:
        """Update the current state (called by gui_app.py on state updates)."""
        self._current_state = state

    def _on_query_llm_clicked(self) -> None:
        """Handle Query LLM button click."""
        if self._suggestion_generator is None:
            self._llm_action_label.configure(
                text="Suggested action: (LLM not available)"
            )
            self._llm_reason_label.configure(text="Reason: No API key configured")
            return

        if self._current_state is None:
            self._llm_action_label.configure(text="Suggested action: (No state)")
            self._llm_reason_label.configure(text="Reason: Waiting for game state")
            return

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
                self._llm_action_label.configure(text="Suggested action: (Querying...)")
                self._llm_reason_label.configure(
                    text="Reason: Waiting for LLM response"
                )
            else:
                self._llm_action_label.configure(text="Suggested action: (Skipped)")
                self._llm_reason_label.configure(
                    text="Reason: Trigger conditions not met"
                )
        except Exception as e:
            self._llm_action_label.configure(text="Suggested action: (Error)")
            self._llm_reason_label.configure(text=f"Reason: {e}")

    def poll_suggestion_future(self) -> None:
        """Check if suggestion future is done and update UI (called periodically)."""
        if self._suggestion_future is not None:
            if getattr(self._suggestion_future, "done", lambda: False)():
                try:
                    action, reason = self._suggestion_future.result(timeout=0)
                    self.update_llm_suggestion(action, reason)
                except Exception as e:
                    self._llm_action_label.configure(text="Suggested action: (Error)")
                    self._llm_reason_label.configure(text=f"Reason: {e}")
                finally:
                    self._suggestion_future = None

    def update_llm_suggestion(self, action: str, reason: str) -> None:
        """Update the LLM suggestion placeholder (call on the Tk main thread)."""

        self._llm_action_label.configure(text=f"Suggested action: {action}")
        self._llm_reason_label.configure(text=f"Reason: {reason}")


__all__ = ["MainWindow"]
