"""Main window layout skeleton (v0.1).

This module provides the root Tk window and the top-level layout containers.
Concrete UI components are added in later tasks.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ui.state_view import StateView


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

        # Middle area split into left/right
        self.main_paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        self.main_paned.grid(row=1, column=0, sticky="nsew")

        self.left_frame = ttk.Frame(self.main_paned)
        self.right_frame = ttk.Frame(self.main_paned)

        # Give both panes initial weights/sizes; actual sizing can be tuned later.
        self.main_paned.add(self.left_frame, weight=1)
        self.main_paned.add(self.right_frame, weight=3)

        # Right pane: detail area 
        self.right_frame.columnconfigure(0, weight=1)
        self.right_frame.rowconfigure(0, weight=1)
        self.state_view = StateView(self.right_frame)
        self.state_view.grid(row=0, column=0, sticky="nsew")

        # Bottom placeholder
        self.bottom_frame = ttk.Frame(self)
        self.bottom_frame.grid(row=2, column=0, sticky="nsew")


__all__ = ["MainWindow"]
