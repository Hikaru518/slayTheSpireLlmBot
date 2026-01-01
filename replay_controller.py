"""replay_controller.py (v0.3 T10)

ReplayController: load trace run, navigate steps, and drive a safe "send + wait next state"
loop on top of the existing CommunicationMod transport (stdout commands, stdin states).

Key constraints from docs/iteration_docs/iteration-v0.3-tech-design.md:
- Send is only allowed when ready_for_command == true && in_game == true
- After sending a command, Replay must wait for the next state before continuing
- Replay must be mutually exclusive with auto-run; in Running state, manual Command Input is disabled
- Pause allows user takeover (manual Command Input enabled) and Replay does not advance
"""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any, Callable, Literal

from trace_loader import TraceRunIndex, TraceStep, load_trace_run

ReplayPhase = Literal[
    "IDLE",
    "LOADED",
    "RUNNING_WAIT_READY",
    "RUNNING_WAIT_USER_CONFIRM",
    "RUNNING_WAIT_NEXT_STATE",
    "PAUSED",
    "STOPPED",
    "ERROR",
]


@dataclass(frozen=True)
class ReplayViewState:
    phase: ReplayPhase
    status: str
    run_dir: str | None
    selected_step_id: int | None
    selected_command: str | None
    # Controls
    can_load: bool
    can_reload: bool
    can_start: bool
    can_pause: bool
    can_stop: bool
    can_prev: bool
    can_next_send: bool
    can_jump: bool
    can_retry_state: bool
    # Guards
    ready_for_command: bool | None
    in_game: bool | None
    waiting_seconds: float | None
    # Trace errors (parse/align warnings)
    trace_errors: list[str]


class ReplayController:
    def __init__(
        self,
        *,
        send_command: Callable[[str], None],
        on_state_changed: Callable[[ReplayViewState], None] | None = None,
        timeout_seconds: float = 60.0,
    ) -> None:
        self._send = send_command
        self._on_state_changed = on_state_changed
        self._timeout_seconds = float(timeout_seconds)

        self._trace: TraceRunIndex | None = None
        self._idx: int = 0

        self._phase: ReplayPhase = "IDLE"
        self._status: str = "Replay: idle"

        # Live state from CommunicationMod (as seen by GUI).
        self._live_state: dict[str, Any] | None = None
        self._live_state_seq: int = 0

        # WAIT_NEXT_STATE bookkeeping.
        self._waiting_since: float | None = None
        self._sent_at_state_seq: int | None = None

        self._emit()

    # ---------- Public API ----------

    def set_on_state_changed(self, cb: Callable[[ReplayViewState], None] | None) -> None:
        self._on_state_changed = cb
        self._emit()

    def load(self, run_dir: str) -> None:
        try:
            self._trace = load_trace_run(run_dir)
        except Exception as e:
            self._trace = None
            self._phase = "ERROR"
            self._status = f"Replay: failed to load trace ({e})"
            self._idx = 0
            self._reset_wait()
            self._emit()
            return

        self._idx = 0
        self._reset_wait()
        self._phase = "LOADED"
        n = len(self._trace.steps) if self._trace else 0
        self._status = f"Replay: loaded ({n} steps)"
        self._emit()

    def reload(self) -> None:
        if self._trace is None:
            return
        self.load(str(self._trace.run_dir))

    def start(self) -> None:
        if self._trace is None or not self._trace.steps:
            return
        if self._phase in ("RUNNING_WAIT_READY", "RUNNING_WAIT_USER_CONFIRM", "RUNNING_WAIT_NEXT_STATE"):
            return
        self._reset_wait()
        # Start always re-checks gating.
        if self._gating_ok():
            self._phase = "RUNNING_WAIT_USER_CONFIRM"
            self._status = "Replay: ready (click Next to send)"
        else:
            self._phase = "RUNNING_WAIT_READY"
            self._status = "Replay: waiting for ready_for_command && in_game..."
        self._emit()

    def pause(self) -> None:
        if self._phase not in ("RUNNING_WAIT_READY", "RUNNING_WAIT_USER_CONFIRM", "RUNNING_WAIT_NEXT_STATE"):
            return
        self._reset_wait()
        self._phase = "PAUSED"
        self._status = "Replay: paused (manual takeover enabled)"
        self._emit()

    def stop(self) -> None:
        # Stop keeps the trace loaded but exits running/waiting.
        self._reset_wait()
        if self._trace is None:
            self._phase = "IDLE"
            self._status = "Replay: idle"
        else:
            self._phase = "STOPPED"
            self._status = "Replay: stopped"
        self._emit()

    def prev(self) -> None:
        if self._trace is None or not self._trace.steps:
            return
        if self._phase == "RUNNING_WAIT_NEXT_STATE":
            return
        if self._idx > 0:
            self._idx -= 1
        self._emit()

    def jump_to_step_id(self, step_id: int) -> bool:
        if self._trace is None:
            return False
        if self._phase == "RUNNING_WAIT_NEXT_STATE":
            return False
        idx = self._trace.step_id_to_index.get(int(step_id))
        if idx is None:
            return False
        self._idx = int(idx)
        self._emit()
        return True

    def next_send(self) -> None:
        """Send the currently selected trace command (if allowed) and wait for next state."""
        if self._trace is None or not self._trace.steps:
            return
        if self._phase != "RUNNING_WAIT_USER_CONFIRM":
            return
        if not self._gating_ok():
            # Keep waiting.
            self._phase = "RUNNING_WAIT_READY"
            self._status = "Replay: waiting for ready_for_command && in_game..."
            self._emit()
            return

        step = self._current_step()
        if step is None:
            self._phase = "ERROR"
            self._status = "Replay: invalid step selection"
            self._emit()
            return

        try:
            self._send(step.command)
        except Exception as e:
            self._phase = "ERROR"
            self._status = f"Replay: failed to send command ({e})"
            self._reset_wait()
            self._emit()
            return

        self._phase = "RUNNING_WAIT_NEXT_STATE"
        self._waiting_since = time.time()
        self._sent_at_state_seq = int(self._live_state_seq)
        self._status = "Replay: waiting for next state..."
        self._emit()

    def retry_state(self) -> None:
        """Best-effort recovery: send STATE without changing replay step."""
        if self._phase != "RUNNING_WAIT_NEXT_STATE":
            return
        if not self._gating_ok():
            # Can't safely send.
            return
        try:
            self._send("STATE")
        except Exception:
            return

    def on_live_state_update(self, state: dict[str, Any] | None, *, state_seq: int) -> None:
        self._live_state = state if isinstance(state, dict) else None
        self._live_state_seq = int(state_seq)

        # Phase transitions based on gating / state arrival.
        if self._phase == "RUNNING_WAIT_READY":
            if self._gating_ok():
                self._phase = "RUNNING_WAIT_USER_CONFIRM"
                self._status = "Replay: ready (click Next to send)"
                self._emit()
                return

        if self._phase == "RUNNING_WAIT_NEXT_STATE":
            sent_at = self._sent_at_state_seq
            if sent_at is not None and self._live_state_seq > sent_at:
                # A new state arrived after the last send.
                self._reset_wait()
                # Advance to next step (if any).
                if self._trace is not None and self._idx < (len(self._trace.steps) - 1):
                    self._idx += 1
                # Re-check gating for next send.
                if self._gating_ok():
                    self._phase = "RUNNING_WAIT_USER_CONFIRM"
                    self._status = "Replay: ready (click Next to send)"
                else:
                    self._phase = "RUNNING_WAIT_READY"
                    self._status = "Replay: waiting for ready_for_command && in_game..."
                self._emit()
                return

    def tick(self) -> None:
        """Called periodically by UI to handle timeouts."""
        if self._phase != "RUNNING_WAIT_NEXT_STATE":
            return
        since = self._waiting_since
        if since is None:
            return
        if (time.time() - since) > self._timeout_seconds:
            # Stay in WAIT_NEXT_STATE but update status; allow Stop / Retry STATE.
            self._status = f"Replay: waiting timed out ({self._timeout_seconds:.0f}s)"
            self._emit()

    def get_view_state(self) -> ReplayViewState:
        return self._build_view_state()

    # ---------- Internals ----------

    def _reset_wait(self) -> None:
        self._waiting_since = None
        self._sent_at_state_seq = None

    def _current_step(self) -> TraceStep | None:
        tr = self._trace
        if tr is None or not tr.steps:
            return None
        if self._idx < 0:
            return None
        if self._idx >= len(tr.steps):
            return None
        return tr.steps[self._idx]

    def _gating_ok(self) -> bool:
        s = self._live_state
        if not isinstance(s, dict):
            return False
        return (s.get("ready_for_command") is True) and (s.get("in_game") is True)

    def _build_view_state(self) -> ReplayViewState:
        tr = self._trace
        step = self._current_step()
        ready = None
        ingame = None
        if isinstance(self._live_state, dict):
            ready = self._live_state.get("ready_for_command")
            ingame = self._live_state.get("in_game")
            ready = bool(ready) if ready is not None else None
            ingame = bool(ingame) if ingame is not None else None

        waiting_secs = None
        if self._phase == "RUNNING_WAIT_NEXT_STATE" and self._waiting_since is not None:
            waiting_secs = max(0.0, time.time() - self._waiting_since)

        loaded = tr is not None and bool(tr.steps)
        running = self._phase in (
            "RUNNING_WAIT_READY",
            "RUNNING_WAIT_USER_CONFIRM",
            "RUNNING_WAIT_NEXT_STATE",
        )
        paused = self._phase == "PAUSED"
        waiting = self._phase == "RUNNING_WAIT_NEXT_STATE"

        can_prev = loaded and (self._idx > 0) and (not waiting)
        can_jump = loaded and (not waiting)
        can_start = loaded and (not running)
        can_pause = running
        can_stop = loaded and (running or paused or self._phase == "STOPPED")

        can_next = (
            loaded
            and (self._phase == "RUNNING_WAIT_USER_CONFIRM")
            and self._gating_ok()
            and (step is not None)
        )

        # Retry is only meaningful while waiting; gating applies to sending STATE too.
        can_retry = waiting and self._gating_ok()

        return ReplayViewState(
            phase=self._phase,
            status=self._status,
            run_dir=str(tr.run_dir) if tr is not None else None,
            selected_step_id=step.step_id if step else None,
            selected_command=step.command if step else None,
            can_load=True,
            can_reload=tr is not None and (not running),
            can_start=can_start,
            can_pause=can_pause,
            can_stop=can_stop,
            can_prev=can_prev,
            can_next_send=can_next,
            can_jump=can_jump,
            can_retry_state=can_retry,
            ready_for_command=ready,
            in_game=ingame,
            waiting_seconds=waiting_secs,
            trace_errors=list(tr.errors) if tr is not None else [],
        )

    def _emit(self) -> None:
        cb = self._on_state_changed
        if cb is None:
            return
        try:
            cb(self._build_view_state())
        except Exception:
            # UI update must be best-effort; never break caller.
            return


__all__ = ["ReplayController", "ReplayViewState", "ReplayPhase"]

