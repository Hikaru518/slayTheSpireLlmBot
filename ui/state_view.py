"""State view components for v0.1.

T5: Show latest raw state JSON in a tab.

Design notes:
- UI updates must happen on the Tk main thread.
- We keep this view focused on rendering; state ingestion happens in run_gui.py.
"""

from __future__ import annotations

import json
import tkinter as tk
from tkinter import ttk
from typing import Any


class StateView(ttk.Frame):
    """Right-side detail area: Notebook with a State JSON tab."""

    def __init__(self, parent: tk.Misc) -> None:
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

        # Initial placeholder
        self.set_state(None)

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


__all__ = ["StateView"]
