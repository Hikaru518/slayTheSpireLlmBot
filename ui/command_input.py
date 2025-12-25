"""Command input component.

Provides an input entry + Send button.
- Enter key sends.
- After sending, clears input and refocuses.

Design note:
- UI callbacks run on the Tk main thread.
- Protocol writes must stay on stdout via transport.send_command().
"""

from __future__ import annotations

import logging
from datetime import datetime
import tkinter as tk
from tkinter import ttk
from typing import Callable

from command_history import CommandHistory
from config import COMMAND_LOG_DIR, COMMAND_LOG_FILE
from transport import send_command


logger = logging.getLogger(__name__)


class CommandInputView(ttk.Frame):
    """Bottom command input bar."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        send_func: Callable[[str], None] = send_command,
        history: CommandHistory | None = None,
        history_limit: int = 50,
        on_history_updated: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent, padding=(6, 6))

        self._send_func = send_func
        self._history = history or CommandHistory()
        self._history_limit = history_limit
        self._on_history_updated = on_history_updated

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=0)

        self._entry = ttk.Entry(self)
        self._entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._entry.bind("<Return>", self._on_send_event)

        self._send_btn = ttk.Button(self, text="Send", command=self.send)
        self._send_btn.grid(row=0, column=1, sticky="e")

        # Best-effort: focus input when created.
        try:
            self._entry.focus_set()
        except Exception:
            pass

    def send(self) -> None:
        """Send current entry text to the protocol transport."""

        raw = self._entry.get()
        command = raw.strip()
        if not command:
            return

        self.send_command_text(command)

        # Clear + refocus for rapid command entry.
        self._entry.delete(0, "end")
        try:
            self._entry.focus_set()
        except Exception:
            pass

    def send_command_text(self, command: str) -> None:
        """Send an explicit command string (used by other UI surfaces).

        This path shares the same history + file logging as manual entry.
        """
        command = (command or "").strip()
        if not command:
            return

        now = datetime.now()

        try:
            self._send_func(command)
        except Exception:
            # Never print to stdout; keep protocol channel clean.
            logger.exception("Failed to send command")
            return

        # Record history and append to file (best-effort; errors logged to stderr).
        self._history.add_command(command, now)
        self._append_to_file(now, command)
        if self._on_history_updated is not None:
            try:
                self._on_history_updated()
            except Exception:
                logger.exception("Failed to notify command history update")

    def set_enabled(self, enabled: bool) -> None:
        """Enable/disable manual command entry (call on Tk main thread)."""
        enabled = bool(enabled)
        try:
            self._entry.configure(state=("normal" if enabled else "disabled"))
        except Exception:
            pass
        try:
            self._send_btn.configure(state=("normal" if enabled else "disabled"))
        except Exception:
            pass

    @property
    def entry_widget(self) -> ttk.Entry:
        """Expose the underlying Entry widget (used for hotkey focus checks)."""
        return self._entry

    def _on_send_event(self, _event: tk.Event) -> str:
        self.send()
        # Prevent default Tk "bell" on Return.
        return "break"

    def _append_to_file(self, timestamp: datetime, command: str) -> None:
        try:
            COMMAND_LOG_DIR.mkdir(parents=True, exist_ok=True)
            log_path = COMMAND_LOG_DIR / COMMAND_LOG_FILE
            line = f"{timestamp.strftime('%Y-%m-%d %H:%M:%S')}\t{command}\n"
            with log_path.open("a", encoding="utf-8") as fp:
                fp.write(line)
        except Exception:
            logger.exception("Failed to append command to log file")


__all__ = ["CommandInputView"]
