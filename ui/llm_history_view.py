"""LLM parsed history tab view.

UI-only component that renders recent parsed suggestion results from the
in-memory `LLMHistory` store.

Design notes:
- Must only be mutated on the Tk main thread.
- Keep it simple: browse-only (no filters / no explicit copy UX).
"""

from __future__ import annotations

import json
import tkinter as tk
from tkinter import ttk
from typing import Any

from llm_history import LLMHistory


def _pretty_json(obj: Any) -> str:
    try:
        return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    except Exception:
        return str(obj) + ("\n" if not str(obj).endswith("\n") else "")


class LLMHistoryView(ttk.Frame):
    """A simple list+detail browser for parsed LLM results (newest first)."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        history: LLMHistory,
        history_limit: int = 50,
    ) -> None:
        super().__init__(parent, padding=(6, 6))

        self._history = history
        self._history_limit = history_limit
        self._records: list[Any] = []

        # Layout: 2 columns (list | details)
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(1, weight=1)

        title = ttk.Label(self, text="LLM History (parsed-only, latest on top)")
        title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))

        # Left list
        list_frame = ttk.Frame(self)
        list_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        self._list = tk.Listbox(list_frame, height=12, exportselection=False)
        self._list.grid(row=0, column=0, sticky="nsew")
        list_scroll_y = ttk.Scrollbar(
            list_frame, orient="vertical", command=self._list.yview
        )
        list_scroll_y.grid(row=0, column=1, sticky="ns")
        self._list.configure(yscrollcommand=list_scroll_y.set)

        # Right details (pretty JSON)
        detail_frame = ttk.Frame(self)
        detail_frame.grid(row=1, column=1, sticky="nsew")
        detail_frame.columnconfigure(0, weight=1)
        detail_frame.rowconfigure(0, weight=1)

        self._detail = tk.Text(
            detail_frame,
            wrap="none",
            height=12,
            undo=False,
        )
        self._detail.grid(row=0, column=0, sticky="nsew")

        detail_scroll_y = ttk.Scrollbar(
            detail_frame, orient="vertical", command=self._detail.yview
        )
        detail_scroll_y.grid(row=0, column=1, sticky="ns")

        detail_scroll_x = ttk.Scrollbar(
            detail_frame, orient="horizontal", command=self._detail.xview
        )
        detail_scroll_x.grid(row=1, column=0, sticky="ew")

        self._detail.configure(
            yscrollcommand=detail_scroll_y.set,
            xscrollcommand=detail_scroll_x.set,
        )
        self._detail.configure(state="disabled")

        self._list.bind("<<ListboxSelect>>", self._on_select)

        self.refresh()

    def refresh(self) -> None:
        """Re-render list from the backing store (call on Tk main thread)."""
        self._records = self._history.get_history(self._history_limit)

        # Preserve selection if possible.
        old_sel = None
        try:
            cur = self._list.curselection()
            if cur:
                old_sel = int(cur[0])
        except Exception:
            old_sel = None

        self._list.delete(0, "end")
        for rec in self._records:
            try:
                ts = rec.timestamp.strftime("%H:%M:%S")
            except Exception:
                ts = "??:??:??"
            scene = getattr(rec, "scene", "UNKNOWN")
            payload = getattr(rec, "payload", {})
            actions = 0
            errors = 0
            if isinstance(payload, dict):
                a = payload.get("action")
                al = payload.get("action_list")
                er = payload.get("errors")
                if isinstance(a, dict) and a:
                    actions = 1
                if isinstance(al, list):
                    actions = len(al)
                if isinstance(er, list):
                    errors = len([x for x in er if x])
            self._list.insert("end", f"{ts}  {scene}  actions={actions}  errors={errors}")

        # Auto-select the newest entry (0) if nothing selected.
        try:
            if self._records:
                sel = old_sel if old_sel is not None else 0
                sel = max(0, min(sel, len(self._records) - 1))
                self._list.selection_clear(0, "end")
                self._list.selection_set(sel)
                self._list.activate(sel)
                self._render_detail(sel)
            else:
                self._render_detail(None)
        except Exception:
            pass

    def _on_select(self, _event: tk.Event) -> None:
        try:
            cur = self._list.curselection()
            idx = int(cur[0]) if cur else None
        except Exception:
            idx = None
        self._render_detail(idx)

    def _render_detail(self, idx: int | None) -> None:
        if idx is None or idx < 0 or idx >= len(self._records):
            text = "<no history>\n"
        else:
            rec = self._records[idx]
            payload = getattr(rec, "payload", {})
            text = _pretty_json(payload)

        self._detail.configure(state="normal")
        self._detail.delete("1.0", "end")
        self._detail.insert("1.0", text)
        self._detail.configure(state="disabled")


__all__ = ["LLMHistoryView"]

