"""Main window layout skeleton (v0.1).

This module provides the root Tk window and the top-level layout containers.
Concrete UI components are added in later tasks.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ui.command_input import CommandInputView
from ui.state_view import StateFieldsView, StateView, StatusBarView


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
        self.state_view = StateView(self.right_frame)
        self.state_view.grid(row=0, column=0, sticky="nsew")

        # Bottom placeholder
        self.bottom_frame = ttk.Frame(self)
        self.bottom_frame.grid(row=2, column=0, sticky="nsew")
        self.bottom_frame.columnconfigure(0, weight=1)

        # Bottom command input 
        self.command_input = CommandInputView(self.bottom_frame)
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


__all__ = ["MainWindow"]
