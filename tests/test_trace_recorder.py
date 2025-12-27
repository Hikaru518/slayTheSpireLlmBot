from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from trace_recorder import TraceRecorder, create_trace_run
import transport


def _read_events(events_path: Path) -> list[dict]:
    lines = events_path.read_text(encoding="utf-8").splitlines()
    out: list[dict] = []
    for ln in lines:
        if not ln.strip():
            continue
        out.append(json.loads(ln))
    return out


def test_trace_recorder_writes_jsonl_and_blobs(tmp_path: Path) -> None:
    run = create_trace_run(tmp_path / "trace_runs")
    tr = TraceRecorder(run, enabled=True)

    plan_id = "plan_test"
    tr.record_state_received(state={"a": 1}, scene="COMBAT", plan_id=plan_id)
    tr.record_prompt_rendered(prompt="hello", scene="COMBAT", plan_id=plan_id)
    tr.record_llm_output(
        raw_text="raw output",
        scene="COMBAT",
        plan_id=plan_id,
        provider="deepseek",
        model="deepseek-chat",
        base_url="https://example.com/v1",
        duration_ms=12,
    )
    tr.record_parsed_result(
        payload={
            "format": "single_action_v0_2",
            "action": "WAIT",
            "reason": "x",
            "errors": [],
        },
        scene="COMBAT",
        plan_id=plan_id,
    )
    s1 = tr.record_command_sent(command="WAIT 1", scene="COMBAT", plan_id=plan_id)
    s2 = tr.record_command_sent(command="WAIT 2", scene="COMBAT", plan_id=plan_id)

    assert s1 == 1
    assert s2 == 2

    events = _read_events(run.events_path)
    assert any(e.get("type") == "state_received" for e in events)
    assert any(e.get("type") == "prompt_rendered" for e in events)
    assert any(e.get("type") == "llm_output" for e in events)
    assert any(e.get("type") == "instructions_parsed" for e in events)

    command_events = [e for e in events if e.get("type") == "command_sent"]
    assert [e.get("step_id") for e in command_events] == sorted(
        [e.get("step_id") for e in command_events]
    )

    # Verify blobs referenced by events exist on disk.
    for e in events:
        for k in ("state_path", "prompt_path", "llm_output_path"):
            p = e.get(k)
            if isinstance(p, str) and p.strip():
                assert (run.run_dir / p).exists()


def test_transport_send_command_records_step_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = create_trace_run(tmp_path / "trace_runs")
    tr = TraceRecorder(run, enabled=True)
    transport.set_trace_recorder(tr)

    # Prevent writing to real stdout during test.
    monkeypatch.setattr(transport.sys, "stdout", io.StringIO())

    transport.send_command("WAIT 123")
    transport.send_command("STATE")

    events = _read_events(run.events_path)
    command_events = [e for e in events if e.get("type") == "command_sent"]
    assert len(command_events) == 2
    assert command_events[0]["step_id"] == 1
    assert command_events[1]["step_id"] == 2
    assert command_events[0]["payload"]["command"] == "WAIT 123"
    assert command_events[1]["payload"]["command"] == "STATE"
