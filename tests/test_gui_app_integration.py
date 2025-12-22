"""
Integration-ish test for gui_app.run_gui() (v0.2 T8).

Goal:
- Verify the runner wires up major subsystems without requiring a real Tk display.
- Avoid actually starting background threads or a Tk mainloop.

Strategy:
- Monkeypatch GUI classes and side-effectful functions with fakes:
  - MainWindow -> FakeMainWindow (records after() scheduling + status updates)
  - StdinReaderThread -> FakeReader (records start/stop)
  - send_ready -> recorder
  - KnowledgeBase.load_all -> recorder
  - setup_logging -> recorder
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any, Callable

import pytest

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))


class FakeStatusBar:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def update_status(self, data: dict[str, Any]) -> None:
        self.calls.append(dict(data))


class FakeLogsPanel:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def append_lines(self, batch: list[str]) -> None:
        self.lines.extend(batch)


class FakeStateView:
    def __init__(self) -> None:
        self.logs_panel = FakeLogsPanel()
        self.states: list[dict[str, Any] | None] = []
        self.prompts: list[str | None] = []

        # gui_app accesses window.state_view.command_history_view.refresh() indirectly
        class _CHV:
            def refresh(self) -> None:
                return

        self.command_history_view = _CHV()

    def set_state(self, state: dict[str, Any] | None) -> None:
        self.states.append(state)

    def set_prompt(self, prompt: str | None) -> None:
        self.prompts.append(prompt)


class FakeStateFieldsView:
    def __init__(self) -> None:
        self.calls: list[dict[Any, Any]] = []

    def update_fields(self, fields: dict[Any, Any]) -> None:
        self.calls.append(dict(fields))


class FakeMainWindow:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.status_bar = FakeStatusBar()
        self.state_view = FakeStateView()
        self.state_fields_view = FakeStateFieldsView()
        self._after_calls: list[tuple[int, Callable[[], Any]]] = []
        self._configure_cb: Callable[[], Any] | None = None
        self._sg = None
        self._state = None
        self._protocols: dict[str, Callable[[], Any]] = {}

    def set_suggestion_generator(self, generator: Any) -> None:
        self._sg = generator

    def set_current_state(self, state: dict[str, Any] | None) -> None:
        self._state = state

    def poll_suggestion_future(self) -> None:
        return

    def set_llm_configure_callback(self, cb: Any) -> None:
        self._configure_cb = cb

    def protocol(self, name: str, func: Callable[[], Any]) -> None:
        self._protocols[name] = func

    def after(self, ms: int, func: Callable[[], Any]) -> None:
        self._after_calls.append((ms, func))

    def mainloop(self) -> None:
        # In tests we don't run the Tk loop; just return.
        return

    def destroy(self) -> None:
        return


class FakeReader:
    def __init__(self, q: Any) -> None:
        self.q = q
        self.started = False
        self.stopped = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True


class FakeKB:
    def __init__(self) -> None:
        self.loaded = False

    def load_all(self) -> None:
        self.loaded = True


def test_run_gui_wires_subsystems(monkeypatch: pytest.MonkeyPatch) -> None:
    import gui_app

    calls: dict[str, int] = {
        "setup_logging": 0,
        "send_ready": 0,
        "kb_load_all": 0,
        "reader_start": 0,
    }

    def fake_setup_logging(*args: Any, **kwargs: Any) -> Any:
        calls["setup_logging"] += 1
        return object()

    def fake_send_ready() -> None:
        calls["send_ready"] += 1

    # Patch the subsystems in gui_app namespace.
    created_windows: list[FakeMainWindow] = []

    def fake_main_window_ctor(*args: Any, **kwargs: Any) -> FakeMainWindow:
        w = FakeMainWindow(*args, **kwargs)
        created_windows.append(w)
        return w

    monkeypatch.setattr(gui_app, "MainWindow", fake_main_window_ctor)
    monkeypatch.setattr(gui_app, "setup_logging", fake_setup_logging)
    monkeypatch.setattr(gui_app, "send_ready", fake_send_ready)

    kb = FakeKB()

    def fake_kb_ctor() -> FakeKB:
        return kb

    monkeypatch.setattr(gui_app, "KnowledgeBase", fake_kb_ctor)

    reader = FakeReader(q=None)

    def fake_reader_ctor(q: Any) -> FakeReader:
        nonlocal reader
        reader = FakeReader(q=q)
        return reader

    monkeypatch.setattr(gui_app, "StdinReaderThread", fake_reader_ctor)

    # Avoid any real LLM init; but still allow the function to run.
    class _LLMCfg:
        api_key = None

    monkeypatch.setattr(gui_app, "get_llm_config", lambda: _LLMCfg())

    # Run
    gui_app.run_gui()

    # Assertions
    assert calls["setup_logging"] == 1
    assert kb.loaded is True
    assert reader.started is True
    assert calls["send_ready"] == 1

    assert len(created_windows) == 1
    window = created_windows[0]

    # Verify after() scheduling happened (3 polling loops).
    # We don't assert exact timings, just that multiple callbacks were registered.
    assert len(window._after_calls) >= 3


