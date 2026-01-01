from __future__ import annotations

from pathlib import Path

from replay_controller import ReplayController


def test_replay_controller_send_waits_for_next_state_then_advances() -> None:
    # Use repo-checked-in fixture data instead of relying on trace_runs/ (gitignored).
    run_dir = (
        Path(__file__).resolve().parent
        / "data"
        / "trace_runs"
        / "20260101-000000-run_test"
    )

    sent: list[str] = []

    def fake_send(cmd: str) -> None:
        sent.append(cmd)

    rc = ReplayController(send_command=fake_send, timeout_seconds=1.0)
    rc.load(str(run_dir))

    # Start without gating: should wait ready.
    rc.on_live_state_update({"ready_for_command": False, "in_game": True}, state_seq=1)
    rc.start()
    assert rc.get_view_state().phase == "RUNNING_WAIT_READY"

    # Now gating ok -> wait for user confirm
    rc.on_live_state_update({"ready_for_command": True, "in_game": True}, state_seq=2)
    assert rc.get_view_state().phase == "RUNNING_WAIT_USER_CONFIRM"

    # Next sends step 1 and waits for next state
    rc.next_send()
    assert sent == ["WAIT 1"]
    assert rc.get_view_state().phase == "RUNNING_WAIT_NEXT_STATE"

    # New state arrives -> advance to step 2 and allow next send
    rc.on_live_state_update({"ready_for_command": True, "in_game": True}, state_seq=3)
    assert rc.get_view_state().phase == "RUNNING_WAIT_USER_CONFIRM"
    assert rc.get_view_state().selected_step_id == 2

