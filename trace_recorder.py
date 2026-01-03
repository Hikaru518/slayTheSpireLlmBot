"""trace_recorder.py (v0.3 T1)

Structured trace logging used for replay/debug.

Design constraints (from docs/iteration_docs/iteration-v0.3-tech-design.md):
- Per-run directory: trace_runs/<timestamp>-<run_id>/
- Append-only JSONL events: events.jsonl
- Large blobs (state/prompt/llm output) stored as files under blobs/ and referenced by relative paths
- step_id increments ONLY for command_sent events (one per actual stdout command)

Important:
- Never write anything to stdout (stdout is protocol-only).
- Trace is best-effort: failures should not break the game loop.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
import uuid
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_filename(s: str) -> str:
    # Conservative filename sanitizer: keep common safe chars, replace others with '_'.
    out = []
    for ch in s or "":
        if ch.isalnum() or ch in ("-", "_", "."):
            out.append(ch)
        else:
            out.append("_")
    return "".join(out) or "blob"


def _json_dumps_line(obj: dict[str, Any]) -> str:
    # JSONL: one JSON object per line.
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


@dataclass(frozen=True)
class TraceRun:
    run_id: str
    run_dir: Path
    events_path: Path
    blobs_dir: Path


def create_trace_run(trace_runs_dir: Path) -> TraceRun:
    trace_runs_dir = Path(trace_runs_dir)
    trace_runs_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    short = uuid.uuid4().hex[:8]
    run_id = f"run_{short}"
    run_dir = trace_runs_dir / f"{ts}-{run_id}"
    blobs_dir = run_dir / "blobs"
    events_path = run_dir / "events.jsonl"

    blobs_dir.mkdir(parents=True, exist_ok=True)
    # Touch events file so tooling/users can find it even before first event.
    run_dir.mkdir(parents=True, exist_ok=True)
    if not events_path.exists():
        events_path.write_text("", encoding="utf-8")

    return TraceRun(
        run_id=run_id, run_dir=run_dir, events_path=events_path, blobs_dir=blobs_dir
    )


class TraceRecorder:
    """Append-only JSONL trace recorder with blob storage."""

    def __init__(self, run: TraceRun, *, enabled: bool = True) -> None:
        self.run = run
        self.enabled = bool(enabled)
        self._lock = threading.Lock()
        self._step_id = 0
        self._blob_seq = 0

    def _append_event(self, event: dict[str, Any]) -> None:
        if not self.enabled:
            return
        # Ensure required fields exist.
        event = dict(event)
        event.setdefault("run_id", self.run.run_id)
        event.setdefault("ts", _utc_now_iso())

        line = _json_dumps_line(event) + "\n"
        # Single lock guards both step_id and file append ordering.
        with self._lock:
            with self.run.events_path.open("a", encoding="utf-8") as f:
                f.write(line)

    def _write_blob_bytes(self, rel_name: str, data: bytes) -> str:
        if not self.enabled:
            return ""
        rel_name = _safe_filename(rel_name)
        rel_path = Path("blobs") / rel_name
        abs_path = self.run.run_dir / rel_path
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic-ish write: write then replace.
        tmp = abs_path.with_suffix(abs_path.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, abs_path)
        return str(rel_path).replace("\\", "/")

    def write_blob_text(
        self, *, kind: str, text: str, plan_id: str | None = None, ext: str = "txt"
    ) -> str:
        if not self.enabled:
            return ""
        with self._lock:
            self._blob_seq += 1
            seq = self._blob_seq
        pid = _safe_filename(plan_id or "noplan")
        name = f"{kind}_{pid}_{seq:05d}.{_safe_filename(ext)}"
        return self._write_blob_bytes(name, (text or "").encode("utf-8"))

    def write_blob_json(
        self, *, kind: str, obj: Any, plan_id: str | None = None, ext: str = "json"
    ) -> str:
        if not self.enabled:
            return ""
        try:
            data = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True).encode(
                "utf-8"
            )
        except Exception:
            data = json.dumps(str(obj), ensure_ascii=False).encode("utf-8")
        with self._lock:
            self._blob_seq += 1
            seq = self._blob_seq
        pid = _safe_filename(plan_id or "noplan")
        name = f"{kind}_{pid}_{seq:05d}.{_safe_filename(ext)}"
        return self._write_blob_bytes(name, data)

    def record_state_received(
        self, *, state: dict[str, Any], scene: str | None, plan_id: str | None
    ) -> None:
        try:
            state_path = self.write_blob_json(
                kind="state", obj=state, plan_id=plan_id, ext="json"
            )
            self._append_event(
                {
                    "type": "state_received",
                    "scene": scene,
                    "plan_id": plan_id,
                    "state_path": state_path or None,
                }
            )
        except Exception:
            # Best-effort: never fail caller.
            return

    def record_prompt_rendered(
        self, *, prompt: str, scene: str | None, plan_id: str | None
    ) -> None:
        try:
            prompt_path = self.write_blob_text(
                kind="prompt", text=prompt, plan_id=plan_id, ext="md"
            )
            self._append_event(
                {
                    "type": "prompt_rendered",
                    "scene": scene,
                    "plan_id": plan_id,
                    "prompt_path": prompt_path or None,
                }
            )
        except Exception:
            return

    def record_llm_output(
        self,
        *,
        raw_text: str,
        scene: str | None,
        plan_id: str | None,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        duration_ms: int | None = None,
    ) -> None:
        try:
            out_path = self.write_blob_text(
                kind="llm_raw", text=raw_text, plan_id=plan_id, ext="txt"
            )
            self._append_event(
                {
                    "type": "llm_output",
                    "scene": scene,
                    "plan_id": plan_id,
                    "provider": provider,
                    "model": model,
                    "base_url": base_url,
                    "duration_ms": duration_ms,
                    "llm_output_path": out_path or None,
                }
            )
        except Exception:
            return

    def record_routing_selected(
        self,
        *,
        scene: str | None,
        plan_id: str | None,
        provider: str | None,
        model: str | None,
        base_url: str | None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        """Record the effective routing decision for this plan/scene."""
        try:
            self._append_event(
                {
                    "type": "routing_selected",
                    "scene": scene,
                    "plan_id": plan_id,
                    "provider": provider,
                    "model": model,
                    "base_url": base_url,
                    "payload": {
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                        "timeout_seconds": timeout_seconds,
                    },
                }
            )
        except Exception:
            return

    def record_parsed_result(
        self, *, payload: dict[str, Any], scene: str | None, plan_id: str | None
    ) -> None:
        try:
            self._append_event(
                {
                    "type": "instructions_parsed",
                    "scene": scene,
                    "plan_id": plan_id,
                    "payload": payload,
                }
            )
        except Exception:
            return

    def record_command_sent(
        self, *, command: str, scene: str | None = None, plan_id: str | None = None
    ) -> int | None:
        """Record an actual protocol command that has been sent to stdout.

        Returns the assigned step_id, or None if tracing is disabled/fails.
        """
        if not self.enabled:
            return None
        try:
            with self._lock:
                self._step_id += 1
                step_id = self._step_id
                # Append is inside lock to keep step_id monotonic in file order.
                event = {
                    "type": "command_sent",
                    "scene": scene,
                    "plan_id": plan_id,
                    "step_id": step_id,
                    "payload": {"command": command},
                    "run_id": self.run.run_id,
                    "ts": _utc_now_iso(),
                }
                line = _json_dumps_line(event) + "\n"
                with self.run.events_path.open("a", encoding="utf-8") as f:
                    f.write(line)
            return step_id
        except Exception:
            return None

    def record_event(
        self,
        *,
        type: str,
        scene: str | None = None,
        plan_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Record a lightweight custom event (no blobs).

        Intended for UI/auto-run/replay controller annotations that don't fit existing event types.
        Note: This does NOT affect step_id (step_id is reserved for actual command_sent events).
        """
        if not self.enabled:
            return
        t = (type or "").strip()
        if not t:
            return
        try:
            event: dict[str, Any] = {"type": t, "scene": scene, "plan_id": plan_id}
            if isinstance(payload, dict) and payload:
                event["payload"] = dict(payload)
            self._append_event(event)
        except Exception:
            return


__all__ = [
    "TraceRun",
    "TraceRecorder",
    "create_trace_run",
]
