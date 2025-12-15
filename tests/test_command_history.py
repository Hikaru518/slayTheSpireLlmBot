from datetime import datetime, timedelta

import pytest

from command_history import CommandHistory


def test_add_and_get_history_order() -> None:
    history = CommandHistory()
    t1 = datetime.now()
    t2 = t1 + timedelta(seconds=1)
    history.add_command("CMD1", t1)
    history.add_command("CMD2", t2)

    records = history.get_history(10)
    assert [r.command for r in records] == ["CMD2", "CMD1"]


def test_get_history_respects_limit() -> None:
    history = CommandHistory()
    base = datetime.now()
    for i in range(5):
        history.add_command(f"C{i}", base + timedelta(seconds=i))

    records = history.get_history(2)
    assert [r.command for r in records] == ["C4", "C3"]


def test_get_history_zero_limit_returns_empty() -> None:
    history = CommandHistory()
    history.add_command("CMD", datetime.now())
    assert history.get_history(0) == []


def test_add_command_validates_types() -> None:
    history = CommandHistory()
    with pytest.raises(TypeError):
        history.add_command(123, datetime.now())  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        history.add_command("CMD", "not a datetime")  # type: ignore[arg-type]


def test_add_command_skips_empty_command() -> None:
    history = CommandHistory()
    history.add_command("", datetime.now())
    assert history.get_history(5) == []
