from __future__ import annotations

from pathlib import Path

from trace_loader import load_trace_run


def test_trace_loader_builds_command_step_index() -> None:
    # Use repo-checked-in fixture data instead of relying on trace_runs/ (gitignored).
    run_dir = (
        Path(__file__).resolve().parent
        / "data"
        / "trace_runs"
        / "20260101-000000-run_test"
    )

    idx = load_trace_run(run_dir)
    assert idx.events_path.exists()
    assert idx.steps
    assert idx.steps[0].step_id == 1
    assert idx.steps[0].command == "WAIT 1"
    assert idx.steps[0].state_before_path == "blobs/state_before.json"
    assert idx.steps[0].state_after_path == "blobs/state_after.json"
    assert idx.steps[0].prompt_path == "blobs/prompt.md"
    assert idx.steps[0].llm_output_path == "blobs/llm.txt"
    assert isinstance(idx.steps[0].parsed_payload, dict)

