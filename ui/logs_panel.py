"""Logs panel.

A read-only Text widget that displays a live log stream.

Design notes:
- UI updates must happen on the Tk main thread.
- This panel is view-only; it never writes to stdout.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class LogsPanel(ttk.Frame):
    """A scrolling, read-only log viewer."""

    def __init__(self, parent: tk.Misc, *, max_lines: int = 1000) -> None:
        super().__init__(parent)

        self._max_lines = max_lines

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self._text = tk.Text(self, wrap="none", height=12, undo=False)
        self._text.grid(row=0, column=0, sticky="nsew")

        scroll_y = ttk.Scrollbar(self, orient="vertical", command=self._text.yview)
        scroll_y.grid(row=0, column=1, sticky="ns")
        self._text.configure(yscrollcommand=scroll_y.set)

        # Read-only by default.
        self._text.configure(state="disabled")

    def append_lines(self, lines: list[str]) -> None:
        """Append formatted log lines to the text widget."""

        if not lines:
            return

        self._text.configure(state="normal")

        for line in lines:
            # Each queue item is already formatted by logging formatter.
            self._text.insert("end", line)
            if not line.endswith("\n"):
                self._text.insert("end", "\n")

        self._trim_to_max_lines()

        # Auto-scroll to bottom.
        self._text.see("end")
        self._text.configure(state="disabled")

    def _trim_to_max_lines(self) -> None:
        """Trim the buffer to at most max_lines by removing from the top."""

        if self._max_lines <= 0:
            # If configured to 0, keep it empty.
            self._text.delete("1.0", "end")
            return

        # Tk Text indices are 1-based: "line.column".
        end_line = int(self._text.index("end-1c").split(".")[0])
        excess = end_line - self._max_lines
        if excess <= 0:
            return

        # Delete the first `excess` lines.
        # Keep from line (excess+1) to end.
        self._text.delete("1.0", f"{excess + 1}.0")


__all__ = ["LogsPanel"]

