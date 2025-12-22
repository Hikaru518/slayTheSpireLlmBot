"""LLM suggestion panel UI (v0.2 T6).

This panel is responsible for:
- displaying the latest suggested action and reason
- offering actions: Use / Refresh / Configure
- showing a compact status indicator (idle/loading/ok/error/not-configured)

Design notes:
- All widget mutations must happen on the Tk main thread.
- This module must not send protocol commands directly; that is owned by the caller.
"""

from __future__ import annotations

from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk
from typing import Callable


@dataclass(frozen=True)
class LLMPanelState:
    """Renderable state for the LLM panel."""

    action: str = ""
    reason: str = ""
    status_text: str = "LLM: idle"
    status_kind: str = "idle"  # idle|loading|ok|error|disabled
    can_use: bool = False
    can_refresh: bool = False
    can_configure: bool = True


def _is_text_entry_widget(widget: tk.Misc | None) -> bool:
    """Return True if focus is in a widget where typing should not trigger hotkeys."""
    if widget is None:
        return False
    try:
        cls = widget.winfo_class()
    except Exception:
        return False
    return cls in ("Entry", "TEntry", "Text")


class LLMPanel(ttk.Frame):
    """Bottom LLM suggestion panel."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_use: Callable[[], None] | None = None,
        on_refresh: Callable[[], None] | None = None,
        on_configure: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent, padding=(6, 6))

        self._on_use = on_use
        self._on_refresh = on_refresh
        self._on_configure = on_configure

        self._style = ttk.Style()
        self._style.configure("LLMPanelAction.TLabel", font=("Segoe UI", 10, "bold"))
        self._style.configure("LLMStatusOk.TLabel", foreground="green")
        self._style.configure("LLMStatusErr.TLabel", foreground="red")
        self._style.configure("LLMStatusDisabled.TLabel", foreground="gray")

        # Layout:
        # row 0: status (right)
        # row 1: action label
        # row 2: reason text (scrollable)
        # row 3: buttons
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        header = ttk.Frame(self)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        self._status_label = ttk.Label(header, text="LLM: idle")
        self._status_label.grid(row=0, column=0, sticky="e")

        self._action_label = ttk.Label(
            self, text="Suggested action: (none)", style="LLMPanelAction.TLabel"
        )
        self._action_label.grid(row=1, column=0, sticky="w", pady=(4, 4))

        reason_frame = ttk.Frame(self)
        reason_frame.grid(row=2, column=0, sticky="nsew")
        reason_frame.columnconfigure(0, weight=1)
        reason_frame.rowconfigure(0, weight=1)

        self._reason_text = tk.Text(
            reason_frame,
            wrap="word",
            height=4,
            undo=False,
        )
        self._reason_text.grid(row=0, column=0, sticky="nsew")

        self._reason_scroll_y = ttk.Scrollbar(
            reason_frame, orient="vertical", command=self._reason_text.yview
        )
        self._reason_scroll_y.grid(row=0, column=1, sticky="ns")
        self._reason_text.configure(yscrollcommand=self._reason_scroll_y.set)

        # Make reason read-only via state toggling.
        self._reason_text.configure(state="disabled")

        btn_row = ttk.Frame(self)
        btn_row.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        btn_row.columnconfigure(0, weight=1)

        self._use_btn = ttk.Button(
            btn_row, text="Use Suggestion (u)", command=self._use
        )
        self._refresh_btn = ttk.Button(
            btn_row, text="Refresh Suggestion (r)", command=self._refresh
        )
        self._cfg_btn = ttk.Button(
            btn_row, text="Configure LLM (c)", command=self._configure
        )

        self._use_btn.grid(row=0, column=0, sticky="w")
        self._refresh_btn.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self._cfg_btn.grid(row=0, column=2, sticky="e")

        self.apply_state(LLMPanelState())

    def apply_state(self, state: LLMPanelState) -> None:
        """Apply a full state update (call on Tk main thread)."""
        action_line = (
            f"Suggested action: {state.action}"
            if state.action
            else "Suggested action: (none)"
        )
        self._action_label.configure(text=action_line)

        self._reason_text.configure(state="normal")
        self._reason_text.delete("1.0", "end")
        self._reason_text.insert("1.0", state.reason or "(no reason)")
        self._reason_text.configure(state="disabled")

        self._status_label.configure(text=state.status_text)
        if state.status_kind == "ok":
            self._status_label.configure(style="LLMStatusOk.TLabel")
        elif state.status_kind == "error":
            self._status_label.configure(style="LLMStatusErr.TLabel")
        elif state.status_kind == "disabled":
            self._status_label.configure(style="LLMStatusDisabled.TLabel")
        else:
            self._status_label.configure(style="TLabel")

        self._use_btn.configure(state=("normal" if state.can_use else "disabled"))
        self._refresh_btn.configure(
            state=("normal" if state.can_refresh else "disabled")
        )
        self._cfg_btn.configure(state=("normal" if state.can_configure else "disabled"))

    def update_suggestion(self, action: str, reason: str) -> None:
        """Update suggestion content (call on Tk main thread)."""
        action = (action or "").strip()
        reason = (reason or "").strip()
        self.apply_state(
            LLMPanelState(
                action=action,
                reason=reason,
                status_text="LLM: ready",
                status_kind="ok",
                can_use=bool(action),
                can_refresh=True,
                can_configure=True,
            )
        )

    def set_status(
        self,
        *,
        status_text: str,
        status_kind: str,
        can_use: bool | None = None,
        can_refresh: bool | None = None,
        can_configure: bool | None = None,
        action: str | None = None,
        reason: str | None = None,
    ) -> None:
        """Update panel status and (optionally) content."""
        current_action = self._action_label.cget("text")
        # Best-effort parse current action back out.
        action_value = ""
        if isinstance(current_action, str) and current_action.startswith(
            "Suggested action:"
        ):
            action_value = current_action.split(":", 1)[1].strip()
            if action_value == "(none)":
                action_value = ""

        current_reason = ""
        try:
            self._reason_text.configure(state="normal")
            current_reason = self._reason_text.get("1.0", "end").strip()
        finally:
            self._reason_text.configure(state="disabled")

        new_action = (action if action is not None else action_value).strip()
        new_reason = (reason if reason is not None else current_reason).strip()

        self.apply_state(
            LLMPanelState(
                action=new_action,
                reason=new_reason,
                status_text=status_text,
                status_kind=status_kind,
                can_use=bool(new_action) if can_use is None else bool(can_use),
                can_refresh=True if can_refresh is None else bool(can_refresh),
                can_configure=True if can_configure is None else bool(can_configure),
            )
        )

    def bind_hotkeys(
        self, root: tk.Misc, *, ignore_if_focus_is: tk.Misc | None = None
    ) -> None:
        """Bind u/r/c to Use/Refresh/Configure on the given root.

        By default hotkeys are global. If `ignore_if_focus_is` is provided, hotkeys
        won't trigger while focus is on that specific widget (e.g., Command Input Entry).
        """

        def _wrap(cb: Callable[[], None]) -> Callable[[tk.Event], str | None]:
            def handler(_event: tk.Event) -> str | None:
                try:
                    focus = root.focus_get()  # type: ignore[attr-defined]
                except Exception:
                    focus = None

                if ignore_if_focus_is is not None and focus == ignore_if_focus_is:
                    return None

                cb()
                return "break"

            return handler

        # Bind both lower/upper to support Shift/CapsLock.
        root.bind_all("<KeyPress-u>", _wrap(self._use))
        root.bind_all("<KeyPress-U>", _wrap(self._use))
        root.bind_all("<KeyPress-r>", _wrap(self._refresh))
        root.bind_all("<KeyPress-R>", _wrap(self._refresh))
        root.bind_all("<KeyPress-c>", _wrap(self._configure))
        root.bind_all("<KeyPress-C>", _wrap(self._configure))

    def _use(self) -> None:
        if self._use_btn.cget("state") == "disabled":
            return
        if self._on_use is not None:
            self._on_use()

    def _refresh(self) -> None:
        if self._refresh_btn.cget("state") == "disabled":
            return
        if self._on_refresh is not None:
            self._on_refresh()

    def _configure(self) -> None:
        if self._cfg_btn.cget("state") == "disabled":
            return
        if self._on_configure is not None:
            self._on_configure()


__all__ = ["LLMPanel", "LLMPanelState"]
