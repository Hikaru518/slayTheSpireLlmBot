"""State view components for v0.1.

T5: Show latest raw state JSON in a tab.
T6: Show a left-side categorized view of common fields.
T7: Show a top status bar for connection/handshake and key fields.

Design notes:
- UI updates must happen on the Tk main thread.
- We keep this view focused on rendering; state ingestion happens in run_gui.py.
"""

from __future__ import annotations

import json
import sys
import tkinter as tk
from tkinter import ttk
from typing import Any

from command_history import CommandHistory
from llm_history import LLMHistory
from state_fields import StateField
from ui.command_history_view import CommandHistoryView
from ui.command_reference import CommandReferenceView
from ui.llm_history_view import LLMHistoryView
from ui.logs_panel import LogsPanel
from ui.types import (
    ConnectionStatus,
    HandshakeStatus,
    RenderedStatusBarData,
    StatusBarData,
    StatusField,
)


def _format_value(value: Any) -> str:
    """Best-effort formatting for compact, human-readable field display."""

    if value is None:
        return "N/A"

    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"

    if isinstance(value, (list, dict)):
        try:
            rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
        except TypeError:
            rendered = str(value)
    else:
        rendered = str(value)

    # Keep the left panel readable.
    if len(rendered) > 200:
        return rendered[:197] + "..."
    return rendered


class StatusBarView(ttk.Frame):
    """Top status bar."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, padding=(6, 4))

        self.columnconfigure(0, weight=1)

        # Raw (typed) values. This makes it easy for readers to learn what each
        # field *can be* by checking `ui/types.py:StatusBarData`.
        self._raw: StatusBarData = {
            "connection": ConnectionStatus.UNKNOWN,
            "handshake": HandshakeStatus.UNKNOWN,
            "ready_for_command": None,
            "in_game": None,
            "screen_type": None,
            "last_state_ts": None,
            "error": None,
        }

        # Rendered values (strings shown in the UI). We keep this separate from
        # `_raw` so the widget update path can cheaply diff strings and only
        # update labels when the displayed value changes.
        # (Also avoids tk.Variable, which can trigger unraisable exceptions in
        # tests without a Tk mainloop.)
        self._rendered: RenderedStatusBarData = {
            StatusField.CONNECTION: ConnectionStatus.UNKNOWN.value,
            StatusField.HANDSHAKE: HandshakeStatus.UNKNOWN.value,
            StatusField.READY_FOR_COMMAND: "N/A",
            StatusField.IN_GAME: "N/A",
            StatusField.SCREEN_TYPE: "N/A",
            StatusField.LAST_STATE_TS: "N/A",
            StatusField.ERROR: "N/A",
        }

        # Styles (error highlight).
        self._style = ttk.Style()
        self._style.configure("StatusBarError.TLabel", foreground="red")

        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, sticky="ew")

        # Lay out as a single row of "Key: Value" pairs.
        self._value_labels: dict[StatusField, ttk.Label] = {}
        fields: list[tuple[str, StatusField]] = [
            ("Connection", StatusField.CONNECTION),
            ("Handshake", StatusField.HANDSHAKE),
            ("ready_for_command", StatusField.READY_FOR_COMMAND),
            ("in_game", StatusField.IN_GAME),
            ("screen_type", StatusField.SCREEN_TYPE),
            ("last_state_ts", StatusField.LAST_STATE_TS),
            ("error", StatusField.ERROR),
        ]

        col = 0
        for title, field in fields:
            key_label = ttk.Label(bar, text=f"{title}:")
            key_label.grid(row=0, column=col, sticky="w", padx=(0, 4))
            col += 1

            value_label = ttk.Label(bar, text=self._rendered[field])
            value_label.grid(row=0, column=col, sticky="w", padx=(0, 12))
            col += 1

            self._value_labels[field] = value_label

        # Let the last column expand so the row uses available width.
        bar.columnconfigure(col - 1, weight=1)

    def update_status(self, data: StatusBarData) -> None:
        """Update status bar values (call on the Tk main thread)."""

        if "connection" in data:
            self._raw["connection"] = data["connection"]
            self._set_value(StatusField.CONNECTION, data["connection"].value)
        if "handshake" in data:
            self._raw["handshake"] = data["handshake"]
            self._set_value(StatusField.HANDSHAKE, data["handshake"].value)
        if "ready_for_command" in data:
            self._raw["ready_for_command"] = data["ready_for_command"]
            self._set_value(
                StatusField.READY_FOR_COMMAND, _format_value(data["ready_for_command"])
            )
        if "in_game" in data:
            self._raw["in_game"] = data["in_game"]
            self._set_value(StatusField.IN_GAME, _format_value(data["in_game"]))
        if "screen_type" in data:
            self._raw["screen_type"] = data["screen_type"]
            self._set_value(StatusField.SCREEN_TYPE, _format_value(data["screen_type"]))
        if "last_state_ts" in data:
            self._raw["last_state_ts"] = data["last_state_ts"]
            self._set_value(
                StatusField.LAST_STATE_TS, _format_value(data["last_state_ts"])
            )
        if "error" in data:
            # Error needs to be obvious. Treat falsy/None as N/A.
            self._raw["error"] = data["error"]
            self._set_value(StatusField.ERROR, _format_value(data["error"]))

        # Highlight error if present.
        is_error = self._rendered[StatusField.ERROR] not in ("N/A", "", "None")
        self._value_labels[StatusField.ERROR].configure(
            style="StatusBarError.TLabel" if is_error else "TLabel"
        )

    def _set_value(self, field: StatusField, value: str) -> None:
        if self._rendered.get(field) == value:
            return
        self._rendered[field] = value
        self._value_labels[field].configure(text=value)


class StateFieldsView(ttk.Frame):
    """Left-side categorized view of common state fields (T6)."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=0)
        self.rowconfigure(2, weight=1)

        self._last_rendered: dict[StateField, str] = {}
        self._value_labels: dict[StateField, ttk.Label] = {}

        top_level = ttk.LabelFrame(self, text="State (top-level)")
        game_state = ttk.LabelFrame(self, text="State (game_state)")

        top_level.grid(row=0, column=0, sticky="nsew", padx=6, pady=(6, 3))
        game_state.grid(row=1, column=0, sticky="nsew", padx=6, pady=(3, 6))

        for frame in (top_level, game_state):
            frame.columnconfigure(0, weight=0)
            frame.columnconfigure(1, weight=1)

        # Top-level fields
        self._add_field_row(
            top_level, 0, "available_commands", StateField.AVAILABLE_COMMANDS
        )
        self._add_field_row(
            top_level, 1, "ready_for_command", StateField.READY_FOR_COMMAND
        )
        self._add_field_row(top_level, 2, "in_game", StateField.IN_GAME)
        self._add_field_row(top_level, 3, "error", StateField.ERROR)

        # game_state-derived field(s)
        self._add_field_row(game_state, 0, "screen_type", StateField.SCREEN_TYPE)

        # Initial placeholders
        self.update_fields({})

    def _add_field_row(
        self, parent: ttk.LabelFrame, row: int, label: str, field: StateField
    ) -> None:
        name_label = ttk.Label(parent, text=f"{label}:")
        name_label.grid(row=row, column=0, sticky="w", padx=(8, 6), pady=4)

        value_label = ttk.Label(parent, text="N/A", anchor="w", justify="left")
        value_label.grid(row=row, column=1, sticky="ew", padx=(0, 8), pady=4)

        self._value_labels[field] = value_label

    def update_fields(self, fields: dict[StateField, Any]) -> None:
        """Update visible field values; only mutate labels when changed."""

        for field, label in self._value_labels.items():
            new_text = _format_value(fields.get(field))
            if self._last_rendered.get(field) == new_text:
                continue
            label.configure(text=new_text)
            self._last_rendered[field] = new_text


class StateView(ttk.Frame):
    """Right-side detail area: Notebook with a State JSON tab."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        command_history: CommandHistory | None = None,
        command_history_limit: int = 50,
        llm_history: LLMHistory | None = None,
        llm_history_limit: int = 50,
    ) -> None:
        super().__init__(parent)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.notebook = ttk.Notebook(self)
        self.notebook.grid(row=0, column=0, sticky="nsew")

        self._json_tab = ttk.Frame(self.notebook)
        self._json_tab.columnconfigure(0, weight=1)
        self._json_tab.rowconfigure(0, weight=1)

        self._json_text = tk.Text(
            self._json_tab,
            wrap="none",
            height=20,
            undo=False,
        )
        self._json_text.grid(row=0, column=0, sticky="nsew")

        self._json_scroll_y = ttk.Scrollbar(
            self._json_tab, orient="vertical", command=self._json_text.yview
        )
        self._json_scroll_y.grid(row=0, column=1, sticky="ns")

        self._json_scroll_x = ttk.Scrollbar(
            self._json_tab, orient="horizontal", command=self._json_text.xview
        )
        self._json_scroll_x.grid(row=1, column=0, sticky="ew")

        self._json_text.configure(
            yscrollcommand=self._json_scroll_y.set,
            xscrollcommand=self._json_scroll_x.set,
        )

        self.notebook.add(self._json_tab, text="State JSON")

        # Command reference tab (T10)
        self._command_ref_tab = CommandReferenceView(self.notebook)
        self.notebook.add(self._command_ref_tab, text="Command Reference")

        # Logs tab (T11)
        self.logs_panel = LogsPanel(self.notebook)
        self.notebook.add(self.logs_panel, text="Logs")

        # Command history tab (moved from CommandInputView)
        self.command_history = command_history or CommandHistory()
        self.command_history_view = CommandHistoryView(
            self.notebook,
            history=self.command_history,
            history_limit=command_history_limit,
        )
        self.notebook.add(self.command_history_view, text="Command History")

        # LLM History tab (v0.3 T7): browse parsed-only suggestion results
        self.llm_history = llm_history or LLMHistory()
        self.llm_history_view = LLMHistoryView(
            self.notebook,
            history=self.llm_history,
            history_limit=llm_history_limit,
        )
        self.notebook.add(self.llm_history_view, text="LLM History")

        # LLM Prompt tab (v0.2 T4)
        self._prompt_tab = ttk.Frame(self.notebook)
        self._prompt_tab.columnconfigure(0, weight=1)
        self._prompt_tab.rowconfigure(0, weight=1)

        self._prompt_text = tk.Text(
            self._prompt_tab,
            wrap="word",
            height=20,
            undo=False,
            font=("Consolas", 10) if sys.platform == "win32" else ("Monaco", 10),
        )
        self._prompt_text.grid(row=0, column=0, sticky="nsew")

        self._prompt_scroll_y = ttk.Scrollbar(
            self._prompt_tab, orient="vertical", command=self._prompt_text.yview
        )
        self._prompt_scroll_y.grid(row=0, column=1, sticky="ns")

        self._prompt_scroll_x = ttk.Scrollbar(
            self._prompt_tab, orient="horizontal", command=self._prompt_text.xview
        )
        self._prompt_scroll_x.grid(row=1, column=0, sticky="ew")

        self._prompt_text.configure(
            yscrollcommand=self._prompt_scroll_y.set,
            xscrollcommand=self._prompt_scroll_x.set,
        )

        self.notebook.add(self._prompt_tab, text="LLM Prompt")

        # Deck Summary tab (v0.4): show current in-memory deck_summary
        self._deck_summary_tab = ttk.Frame(self.notebook)
        self._deck_summary_tab.columnconfigure(0, weight=1)
        self._deck_summary_tab.rowconfigure(0, weight=1)

        self._deck_summary_text = tk.Text(
            self._deck_summary_tab,
            wrap="word",
            height=20,
            undo=False,
            font=("Consolas", 10) if sys.platform == "win32" else ("Monaco", 10),
        )
        self._deck_summary_text.grid(row=0, column=0, sticky="nsew")

        self._deck_summary_scroll_y = ttk.Scrollbar(
            self._deck_summary_tab,
            orient="vertical",
            command=self._deck_summary_text.yview,
        )
        self._deck_summary_scroll_y.grid(row=0, column=1, sticky="ns")

        self._deck_summary_scroll_x = ttk.Scrollbar(
            self._deck_summary_tab,
            orient="horizontal",
            command=self._deck_summary_text.xview,
        )
        self._deck_summary_scroll_x.grid(row=1, column=0, sticky="ew")

        self._deck_summary_text.configure(
            yscrollcommand=self._deck_summary_scroll_y.set,
            xscrollcommand=self._deck_summary_scroll_x.set,
        )
        self._deck_summary_text.configure(state="disabled")

        self.notebook.add(self._deck_summary_tab, text="Deck Summary")

        # Initial placeholder
        self.set_state(None)
        self.set_prompt(None)
        self.set_deck_summary(None)

    def set_state(self, state: dict[str, Any] | None) -> None:
        """Render the provided state as pretty-printed JSON."""

        if state is None:
            rendered = "<no state received yet>\n"
        else:
            rendered = json.dumps(state, indent=2, sort_keys=True, ensure_ascii=False)
            rendered += "\n"

        # Replace content efficiently
        self._json_text.configure(state="normal")
        self._json_text.delete("1.0", "end")
        self._json_text.insert("1.0", rendered)
        self._json_text.configure(state="disabled")

    def set_prompt(self, prompt: str | None) -> None:
        """Update the LLM prompt tab content."""
        if prompt is None:
            rendered = "<no prompt generated yet>\n"
        else:
            rendered = prompt
            if not rendered.endswith("\n"):
                rendered += "\n"

        # Replace content efficiently
        self._prompt_text.configure(state="normal")
        self._prompt_text.delete("1.0", "end")
        self._prompt_text.insert("1.0", rendered)
        self._prompt_text.configure(state="disabled")

    def set_deck_summary(self, deck_summary: str | None) -> None:
        """Update the Deck Summary tab content."""
        if deck_summary is None or not str(deck_summary).strip():
            rendered = "<no deck summary yet>\n"
        else:
            rendered = str(deck_summary).strip()
            if not rendered.endswith("\n"):
                rendered += "\n"

        self._deck_summary_text.configure(state="normal")
        self._deck_summary_text.delete("1.0", "end")
        self._deck_summary_text.insert("1.0", rendered)
        self._deck_summary_text.configure(state="disabled")


__all__ = ["StatusBarView", "StateFieldsView", "StateView"]
