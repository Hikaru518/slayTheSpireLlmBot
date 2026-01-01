"""trace_loader.py (v0.3 T10)

Load a recorded trace run from `trace_runs/<run>/events.jsonl` and build a step index
for GUI Replay.

Design intent (docs/iteration_docs/iteration-v0.3-tech-design.md):
- step_id is defined by `command_sent` events only (one per actual stdout command)
- Replay UI navigates by step_id and can jump to any step
- Best-effort alignment for context objects:
  - state(before/after), prompt, llm_output, instructions_parsed

This module is best-effort and should be tolerant to partial/malformed traces:
- invalid JSONL lines are skipped and reported as errors
- missing blobs are tolerated (display layer can show "<missing>")
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TraceStep:
    step_id: int
    command: str
    scene: str | None
    plan_id: str | None
    # Best-effort "expected" context paths (relative to run_dir).
    state_before_path: str | None = None
    state_after_path: str | None = None
    prompt_path: str | None = None
    llm_output_path: str | None = None
    parsed_payload: dict[str, Any] | None = None


@dataclass(frozen=True)
class TraceRunIndex:
    run_dir: Path
    events_path: Path
    steps: list[TraceStep]
    step_id_to_index: dict[int, int]
    errors: list[str]

    def get_step(self, step_id: int) -> TraceStep | None:
        idx = self.step_id_to_index.get(int(step_id))
        if idx is None:
            return None
        if idx < 0 or idx >= len(self.steps):
            return None
        return self.steps[idx]


def list_trace_runs(trace_runs_dir: Path) -> list[Path]:
    """Return candidate run directories under trace_runs_dir (newest first by name)."""
    root = Path(trace_runs_dir)
    if not root.exists() or not root.is_dir():
        return []
    out: list[Path] = []
    try:
        for p in root.iterdir():
            if not p.is_dir():
                continue
            if (p / "events.jsonl").exists():
                out.append(p)
    except Exception:
        return []
    # Directory names are timestamp-prefixed (YYYYmmdd-HHMMSS-...), so lexical sort works.
    return sorted(out, reverse=True)


def load_trace_run(run_dir: Path) -> TraceRunIndex:
    """Load `events.jsonl` and build a command_sent(step_id) index."""
    run_dir = Path(run_dir)
    events_path = run_dir / "events.jsonl"
    errors: list[str] = []

    if not events_path.exists():
        return TraceRunIndex(
            run_dir=run_dir,
            events_path=events_path,
            steps=[],
            step_id_to_index={},
            errors=[f"events.jsonl not found: {events_path}"],
        )

    # Best-effort caches for aligning context to a step.
    last_state_path: str | None = None
    prompt_by_plan: dict[str, str | None] = {}
    llm_by_plan: dict[str, str | None] = {}
    parsed_by_plan: dict[str, dict[str, Any] | None] = {}

    steps: list[TraceStep] = []
    step_id_to_index: dict[int, int] = {}

    # Track the latest step awaiting an "after state".
    last_step_needing_after: int | None = None  # index in steps list

    try:
        lines = events_path.read_text(encoding="utf-8").splitlines()
    except Exception as e:
        return TraceRunIndex(
            run_dir=run_dir,
            events_path=events_path,
            steps=[],
            step_id_to_index={},
            errors=[f"failed to read events.jsonl: {e}"],
        )

    for i, ln in enumerate(lines, start=1):
        if not ln.strip():
            continue
        try:
            ev = json.loads(ln)
        except Exception as e:
            errors.append(f"line {i}: invalid json ({e})")
            continue
        if not isinstance(ev, dict):
            errors.append(f"line {i}: event is not an object")
            continue

        et = ev.get("type")
        if not isinstance(et, str):
            continue
        scene = ev.get("scene") if isinstance(ev.get("scene"), str) else None
        plan_id = ev.get("plan_id") if isinstance(ev.get("plan_id"), str) else None

        if et == "state_received":
            p = ev.get("state_path")
            if isinstance(p, str) and p.strip():
                last_state_path = p.strip()
                # If we just sent a command and are waiting for "after", associate it.
                if last_step_needing_after is not None:
                    try:
                        idx = int(last_step_needing_after)
                        if 0 <= idx < len(steps):
                            cur = steps[idx]
                            if cur.state_after_path is None:
                                steps[idx] = TraceStep(
                                    step_id=cur.step_id,
                                    command=cur.command,
                                    scene=cur.scene,
                                    plan_id=cur.plan_id,
                                    state_before_path=cur.state_before_path,
                                    state_after_path=p.strip(),
                                    prompt_path=cur.prompt_path,
                                    llm_output_path=cur.llm_output_path,
                                    parsed_payload=cur.parsed_payload,
                                )
                    except Exception:
                        pass
                    finally:
                        last_step_needing_after = None
            continue

        if et == "prompt_rendered":
            pp = ev.get("prompt_path")
            if plan_id is not None:
                prompt_by_plan[plan_id] = pp.strip() if isinstance(pp, str) and pp.strip() else None
            continue

        if et == "llm_output":
            lp = ev.get("llm_output_path")
            if plan_id is not None:
                llm_by_plan[plan_id] = lp.strip() if isinstance(lp, str) and lp.strip() else None
            continue

        if et == "instructions_parsed":
            payload = ev.get("payload")
            if plan_id is not None:
                parsed_by_plan[plan_id] = payload if isinstance(payload, dict) else None
            continue

        if et == "command_sent":
            sid = ev.get("step_id")
            payload = ev.get("payload")
            cmd: str | None = None
            if isinstance(payload, dict):
                c = payload.get("command")
                if isinstance(c, str) and c.strip():
                    cmd = c.strip()
            if not isinstance(sid, int) or sid <= 0 or not cmd:
                errors.append(f"line {i}: invalid command_sent (step_id/cmd missing)")
                continue

            step = TraceStep(
                step_id=sid,
                command=cmd,
                scene=scene,
                plan_id=plan_id,
                state_before_path=last_state_path,
                state_after_path=None,
                prompt_path=prompt_by_plan.get(plan_id or "", None) if plan_id else None,
                llm_output_path=llm_by_plan.get(plan_id or "", None) if plan_id else None,
                parsed_payload=parsed_by_plan.get(plan_id or "", None) if plan_id else None,
            )
            step_id_to_index[sid] = len(steps)
            steps.append(step)
            last_step_needing_after = len(steps) - 1
            continue

    # Sort by step_id just in case file order is weird, but keep mapping consistent.
    # If duplicates exist, prefer the first occurrence.
    steps_sorted = sorted(steps, key=lambda s: s.step_id)
    if steps_sorted != steps:
        new_map: dict[int, int] = {}
        deduped: list[TraceStep] = []
        for s in steps_sorted:
            if s.step_id in new_map:
                continue
            new_map[s.step_id] = len(deduped)
            deduped.append(s)
        steps = deduped
        step_id_to_index = new_map

    return TraceRunIndex(
        run_dir=run_dir,
        events_path=events_path,
        steps=steps,
        step_id_to_index=step_id_to_index,
        errors=errors,
    )


__all__ = [
    "TraceRunIndex",
    "TraceStep",
    "list_trace_runs",
    "load_trace_run",
]

