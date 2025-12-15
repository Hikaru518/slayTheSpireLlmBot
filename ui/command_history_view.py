"""Command history tab view.

This is a UI-only component that renders recent command history from the
in-memory `CommandHistory` store.

Design notes:
- Must only be mutated on the Tk main thread.
- Avoid tk.Variable for test stability; update widgets via configure()/Listbox ops.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from command_history import CommandHistory


class CommandHistoryView(ttk.Frame):
    """A simple list view of recent commands (newest at top)."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        history: CommandHistory,
        history_limit: int = 50,
    ) -> None:
        super().__init__(parent, padding=(6, 6))

        self._history = history
        self._history_limit = history_limit

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        title = ttk.Label(self, text="Command History (latest on top)")
        title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))

        self._list = tk.Listbox(self, height=12)
        self._list.grid(row=1, column=0, sticky="nsew")

        scroll_y = ttk.Scrollbar(self, orient="vertical", command=self._list.yview)
        scroll_y.grid(row=1, column=1, sticky="ns")
        self._list.configure(yscrollcommand=scroll_y.set)

        self.refresh()

    def refresh(self) -> None:
        """Re-render history from the backing store (call on Tk main thread)."""

        records = self._history.get_history(self._history_limit)

        self._list.delete(0, "end")
        for record in records:
            rendered_ts = record.timestamp.strftime("%H:%M:%S")
            self._list.insert("end", f"{rendered_ts}  {record.command}")


__all__ = ["CommandHistoryView"]


