from datetime import datetime, timedelta

import pytest

from llm_history import LLMHistory


def test_add_and_get_history_order() -> None:
    history = LLMHistory()
    t1 = datetime.now()
    t2 = t1 + timedelta(seconds=1)

    history.add_record(timestamp=t1, scene="map", payload={"x": 1})
    history.add_record(timestamp=t2, scene="COMBAT", payload={"x": 2})

    records = history.get_history(10)
    assert [r.scene for r in records] == ["COMBAT", "MAP"]
    assert [r.payload.get("x") for r in records] == [2, 1]


def test_get_history_respects_limit() -> None:
    history = LLMHistory()
    base = datetime.now()
    for i in range(5):
        history.add_record(timestamp=base + timedelta(seconds=i), scene="MAP", payload={"i": i})

    records = history.get_history(2)
    assert [r.payload.get("i") for r in records] == [4, 3]


def test_get_history_zero_limit_returns_empty() -> None:
    history = LLMHistory()
    history.add_record(timestamp=datetime.now(), scene="MAP", payload={"x": 1})
    assert history.get_history(0) == []


def test_add_record_validates_types() -> None:
    history = LLMHistory()

    with pytest.raises(TypeError):
        history.add_record(timestamp="not a datetime", scene="MAP", payload={})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        history.add_record(timestamp=datetime.now(), scene=123, payload={})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        history.add_record(timestamp=datetime.now(), scene="MAP", payload="not a dict")  # type: ignore[arg-type]


def test_empty_scene_becomes_unknown() -> None:
    history = LLMHistory()
    history.add_record(timestamp=datetime.now(), scene="   ", payload={"x": 1})
    records = history.get_history(1)
    assert records[0].scene == "UNKNOWN"

