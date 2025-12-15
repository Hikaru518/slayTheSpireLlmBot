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
        history_limit: int = 50,
    ) -> None:
        super().__init__(parent, padding=(6, 6))

        self._send_func = send_func
        self._history = CommandHistory()
        self._history_limit = history_limit

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=0)
        self.rowconfigure(1, weight=1)

        self._entry = ttk.Entry(self)
        self._entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._entry.bind("<Return>", self._on_send_event)

        self._send_btn = ttk.Button(self, text="Send", command=self.send)
        self._send_btn.grid(row=0, column=1, sticky="e")

        # History list (label + listbox, newest at top)
        history_frame = ttk.Frame(self)
        history_frame.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(6, 0))
        history_frame.columnconfigure(0, weight=1)
        history_frame.rowconfigure(1, weight=1)

        history_label = ttk.Label(history_frame, text="Command History (latest on top)")
        history_label.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))

        self._history_list = tk.Listbox(history_frame, height=6)
        self._history_list.grid(row=1, column=0, sticky="nsew")

        scroll_y = ttk.Scrollbar(
            history_frame, orient="vertical", command=self._history_list.yview
        )
        scroll_y.grid(row=1, column=1, sticky="ns")
        self._history_list.configure(yscrollcommand=scroll_y.set)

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
        self._refresh_history()

        # Clear + refocus for rapid command entry.
        self._entry.delete(0, "end")
        try:
            self._entry.focus_set()
        except Exception:
            pass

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

    def _refresh_history(self) -> None:
        try:
            records = self._history.get_history(self._history_limit)
        except Exception:
            logger.exception("Failed to refresh command history view")
            return

        self._history_list.delete(0, "end")
        for record in records:
            rendered_ts = record.timestamp.strftime("%H:%M:%S")
            self._history_list.insert("end", f"{rendered_ts}  {record.command}")


__all__ = ["CommandInputView"]
