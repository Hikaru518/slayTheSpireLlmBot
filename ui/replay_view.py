"""Replay tab UI (v0.3 T10).

This view is intentionally "thin": it renders controls and delegates logic/state
to `replay_controller.ReplayController`.
"""

from __future__ import annotations

import json
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from typing import Any

from config import get_trace_runs_dir
from replay_controller import ReplayController, ReplayViewState
from trace_loader import TraceRunIndex, TraceStep, list_trace_runs, load_trace_run


def _pretty_json(obj: Any) -> str:
    try:
        return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    except Exception:
        return str(obj) + "\n"


def _read_text_best_effort(path: Path, *, max_chars: int = 20000) -> str:
    try:
        txt = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"<failed to read {path}: {e}>\n"
    if len(txt) > max_chars:
        return txt[:max_chars] + f"\n\n<... truncated to {max_chars} chars ...>\n"
    if not txt.endswith("\n"):
        txt += "\n"
    return txt


class ReplayView(ttk.Frame):
    def __init__(self, parent: tk.Misc, *, controller: ReplayController | None = None) -> None:
        super().__init__(parent, padding=(6, 6))

        self._controller: ReplayController | None = None
        self._last_view_state: ReplayViewState | None = None
        self._last_trace: TraceRunIndex | None = None
        self._live_state: dict[str, Any] | None = None
        # Display name -> absolute path mapping for the run combobox.
        self._run_paths: dict[str, str] = {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # Controls row
        controls = ttk.Frame(self)
        controls.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        # Three-row toolbar to avoid horizontal clipping.
        controls.columnconfigure(99, weight=1)

        self._run_var = tk.StringVar(value="")
        self._run_combo = ttk.Combobox(
            controls, textvariable=self._run_var, width=32, state="readonly"
        )
        self._run_combo.grid(row=0, column=0, sticky="w")

        self._refresh_runs_btn = ttk.Button(
            controls, text="Refresh runs", command=self.refresh_runs
        )
        self._refresh_runs_btn.grid(row=0, column=1, sticky="w", padx=(6, 0))

        self._load_btn = ttk.Button(controls, text="Load", command=self._on_load)
        self._load_btn.grid(row=0, column=2, sticky="w", padx=(12, 0))

        self._reload_btn = ttk.Button(controls, text="Reload", command=self._on_reload)
        self._reload_btn.grid(row=0, column=3, sticky="w", padx=(6, 0))

        self._start_btn = ttk.Button(controls, text="Start", command=self._on_start)
        self._start_btn.grid(row=1, column=0, sticky="w", pady=(6, 0))

        self._pause_btn = ttk.Button(controls, text="Pause", command=self._on_pause)
        self._pause_btn.grid(row=1, column=1, sticky="w", padx=(6, 0), pady=(6, 0))

        self._stop_btn = ttk.Button(controls, text="Stop", command=self._on_stop)
        self._stop_btn.grid(row=1, column=2, sticky="w", padx=(6, 0), pady=(6, 0))

        self._prev_btn = ttk.Button(controls, text="Prev", command=self._on_prev)
        self._prev_btn.grid(row=1, column=3, sticky="w", padx=(12, 0), pady=(6, 0))

        self._next_btn = ttk.Button(controls, text="Next (Send)", command=self._on_next)
        self._next_btn.grid(row=1, column=4, sticky="w", padx=(6, 0), pady=(6, 0))

        self._retry_state_btn = ttk.Button(
            controls, text="Retry STATE", command=self._on_retry_state
        )
        self._retry_state_btn.grid(row=2, column=0, sticky="w", pady=(6, 0))

        ttk.Label(controls, text="Jump step_id:").grid(
            row=2, column=1, sticky="e", padx=(12, 6), pady=(6, 0)
        )
        self._jump_var = tk.StringVar(value="")
        self._jump_entry = ttk.Entry(controls, textvariable=self._jump_var, width=10)
        self._jump_entry.grid(row=2, column=2, sticky="w", pady=(6, 0))
        self._jump_btn = ttk.Button(controls, text="Go", command=self._on_jump)
        self._jump_btn.grid(row=2, column=3, sticky="w", padx=(6, 0), pady=(6, 0))

        # Spacer to keep row 2 from cramping when window is wide.
        ttk.Frame(controls).grid(row=2, column=99, sticky="ew")

        self._status_label = ttk.Label(self, text="Replay: idle")
        self._status_label.grid(row=2, column=0, sticky="ew", pady=(6, 0))

        # Split view: expected vs actual
        panes = tk.PanedWindow(self, orient=tk.HORIZONTAL)
        panes.grid(row=1, column=0, sticky="nsew")

        left = ttk.LabelFrame(panes, text="Expected (Trace)", padding=(6, 4))
        right = ttk.LabelFrame(panes, text="Actual (Live)", padding=(6, 4))
        for f in (left, right):
            f.columnconfigure(0, weight=1)
            f.rowconfigure(0, weight=1)

        panes.add(left, minsize=360, stretch="always")
        panes.add(right, minsize=360, stretch="always")

        self._expected_text = tk.Text(left, wrap="none", height=20, undo=False)
        self._expected_text.grid(row=0, column=0, sticky="nsew")
        left_scroll = ttk.Scrollbar(left, orient="vertical", command=self._expected_text.yview)
        left_scroll.grid(row=0, column=1, sticky="ns")
        self._expected_text.configure(yscrollcommand=left_scroll.set)
        self._expected_text.configure(state="disabled")

        self._actual_text = tk.Text(right, wrap="none", height=20, undo=False)
        self._actual_text.grid(row=0, column=0, sticky="nsew")
        right_scroll = ttk.Scrollbar(right, orient="vertical", command=self._actual_text.yview)
        right_scroll.grid(row=0, column=1, sticky="ns")
        self._actual_text.configure(yscrollcommand=right_scroll.set)
        self._actual_text.configure(state="disabled")

        # Initial runs list.
        self.refresh_runs()

        # Attach controller (if provided).
        if controller is not None:
            self.set_controller(controller)

        # Periodic timeout ticks (safe even if controller is None).
        self.after(200, self._tick)

    def set_controller(self, controller: ReplayController | None) -> None:
        self._controller = controller
        if controller is not None:
            controller.set_on_state_changed(self._on_controller_state)
        self._apply_view_state(controller.get_view_state() if controller else None)

    def refresh_runs(self) -> None:
        root = get_trace_runs_dir()
        runs = list_trace_runs(root)
        # Show only folder names in the dropdown (more readable than full paths).
        # Keep a mapping to resolve back to the absolute path.
        mapping: dict[str, str] = {}
        values: list[str] = []
        for p in runs:
            name = p.name
            # Extremely unlikely but handle collisions defensively.
            if name in mapping:
                name = f"{name} ({p.parent.name})"
            mapping[name] = str(p)
            values.append(name)
        self._run_paths = mapping
        try:
            self._run_combo.configure(values=values)
        except Exception:
            pass
        if values and (self._run_var.get() not in values):
            self._run_var.set(values[0])

    def set_live_state(self, state: dict[str, Any] | None) -> None:
        self._live_state = state if isinstance(state, dict) else None
        self._render_actual()

    # ---------- Callbacks ----------

    def _tick(self) -> None:
        try:
            if self._controller is not None:
                self._controller.tick()
        finally:
            self.after(200, self._tick)

    def _on_controller_state(self, st: ReplayViewState) -> None:
        self._apply_view_state(st)

    def _on_load(self) -> None:
        if self._controller is None:
            return
        key = self._run_var.get().strip()
        if not key:
            return
        run_dir = self._run_paths.get(key)
        if not run_dir:
            return
        self._controller.load(run_dir)

    def _on_reload(self) -> None:
        if self._controller is None:
            return
        self._controller.reload()

    def _on_start(self) -> None:
        if self._controller is None:
            return
        self._controller.start()

    def _on_pause(self) -> None:
        if self._controller is None:
            return
        self._controller.pause()

    def _on_stop(self) -> None:
        if self._controller is None:
            return
        self._controller.stop()

    def _on_prev(self) -> None:
        if self._controller is None:
            return
        self._controller.prev()

    def _on_next(self) -> None:
        if self._controller is None:
            return
        self._controller.next_send()

    def _on_retry_state(self) -> None:
        if self._controller is None:
            return
        self._controller.retry_state()

    def _on_jump(self) -> None:
        if self._controller is None:
            return
        raw = self._jump_var.get().strip()
        try:
            sid = int(raw)
        except Exception:
            return
        self._controller.jump_to_step_id(sid)

    # ---------- Rendering ----------

    def _apply_view_state(self, st: ReplayViewState | None) -> None:
        self._last_view_state = st
        if st is None:
            self._status_label.configure(text="Replay: idle")
            self._set_btn(self._reload_btn, False)
            self._set_btn(self._start_btn, False)
            self._set_btn(self._pause_btn, False)
            self._set_btn(self._stop_btn, False)
            self._set_btn(self._prev_btn, False)
            self._set_btn(self._next_btn, False)
            self._set_btn(self._jump_btn, False)
            self._set_btn(self._retry_state_btn, False)
            return

        self._status_label.configure(text=st.status)

        self._set_btn(self._load_btn, st.can_load)
        self._set_btn(self._reload_btn, st.can_reload)
        self._set_btn(self._start_btn, st.can_start)
        self._set_btn(self._pause_btn, st.can_pause)
        self._set_btn(self._stop_btn, st.can_stop)
        self._set_btn(self._prev_btn, st.can_prev)
        self._set_btn(self._next_btn, st.can_next_send)
        self._set_btn(self._jump_btn, st.can_jump)
        self._set_btn(self._retry_state_btn, st.can_retry_state)

        # Re-render expected when selection changes.
        self._render_expected()

    @staticmethod
    def _set_btn(btn: ttk.Button, enabled: bool) -> None:
        try:
            btn.configure(state=("normal" if enabled else "disabled"))
        except Exception:
            pass

    def _render_expected(self) -> None:
        c = self._controller
        if c is None:
            self._write_text(self._expected_text, "<no controller>\n")
            return
        st = c.get_view_state()
        # Build a best-effort expected view by re-loading trace index from controller state
        # (controller uses trace_loader internally, but does not expose it directly).
        # We load again only when needed.
        if st.run_dir and (self._last_trace is None or str(self._last_trace.run_dir) != st.run_dir):
            try:
                self._last_trace = load_trace_run(st.run_dir)
            except Exception:
                self._last_trace = None

        tr = self._last_trace
        if tr is None or not tr.steps or st.selected_step_id is None:
            msg = "<no trace loaded>\n"
            if tr is not None and tr.errors:
                msg += "\nTrace errors:\n" + "\n".join([f"- {e}" for e in tr.errors[:20]]) + "\n"
            self._write_text(self._expected_text, msg)
            return

        step = tr.get_step(int(st.selected_step_id))
        if step is None:
            self._write_text(self._expected_text, "<invalid step>\n")
            return

        parts: list[str] = []
        parts.append(f"step_id: {step.step_id}\n")
        parts.append(f"command_to_send: {step.command}\n")
        if step.scene:
            parts.append(f"scene: {step.scene}\n")
        if step.plan_id:
            parts.append(f"plan_id: {step.plan_id}\n")
        parts.append("\n---\n")

        # state(before)
        if step.state_before_path:
            parts.append("state(before):\n")
            parts.append(_read_text_best_effort(tr.run_dir / step.state_before_path))
        else:
            parts.append("state(before): <missing>\n")
        parts.append("\n---\n")

        # prompt
        if step.prompt_path:
            parts.append("prompt:\n")
            parts.append(_read_text_best_effort(tr.run_dir / step.prompt_path))
        else:
            parts.append("prompt: <missing>\n")
        parts.append("\n---\n")

        # llm raw output
        if step.llm_output_path:
            parts.append("llm_raw_output:\n")
            parts.append(_read_text_best_effort(tr.run_dir / step.llm_output_path))
        else:
            parts.append("llm_raw_output: <missing>\n")
        parts.append("\n---\n")

        # parsed
        parts.append("parsed_instructions:\n")
        if isinstance(step.parsed_payload, dict):
            parts.append(_pretty_json(step.parsed_payload))
        else:
            parts.append("<missing>\n")

        parts.append("\n---\n")
        if step.state_after_path:
            parts.append("state(after) [trace expected]:\n")
            parts.append(_read_text_best_effort(tr.run_dir / step.state_after_path))
        else:
            parts.append("state(after) [trace expected]: <missing>\n")

        if tr.errors:
            parts.append("\n---\nTrace errors:\n")
            parts.extend([f"- {e}\n" for e in tr.errors[:20]])

        self._write_text(self._expected_text, "".join(parts))

    def _render_actual(self) -> None:
        st = self._last_view_state
        parts: list[str] = []
        if st is not None:
            parts.append(f"ready_for_command: {st.ready_for_command}\n")
            parts.append(f"in_game: {st.in_game}\n")
            if st.waiting_seconds is not None:
                parts.append(f"waiting_seconds: {st.waiting_seconds:.1f}\n")
            parts.append("\n---\n")
        if self._live_state is None:
            parts.append("<no live state>\n")
        else:
            parts.append(_pretty_json(self._live_state))
        self._write_text(self._actual_text, "".join(parts))

    @staticmethod
    def _write_text(widget: tk.Text, text: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")


__all__ = ["ReplayView"]

