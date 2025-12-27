from __future__ import annotations

import json
from pathlib import Path

import config


def test_runtime_config_trace_enabled(tmp_path: Path, monkeypatch) -> None:
    # Point runtime config to a temp file.
    cfg_path = tmp_path / "runtime_config.json"
    cfg_path.write_text(json.dumps({"trace_enabled": False}), encoding="utf-8")
    monkeypatch.setattr(config, "RUNTIME_CONFIG_PATH", cfg_path)

    # No env override: should read False from file.
    monkeypatch.delenv("STS_TRACE_ENABLED", raising=False)
    assert config.get_trace_enabled() is False

    # Env override should win.
    monkeypatch.setenv("STS_TRACE_ENABLED", "1")
    assert config.get_trace_enabled() is True


def test_runtime_config_trace_runs_dir(tmp_path: Path, monkeypatch) -> None:
    cfg_path = tmp_path / "runtime_config.json"
    cfg_path.write_text(json.dumps({"trace_runs_dir": "my_traces"}), encoding="utf-8")
    monkeypatch.setattr(config, "RUNTIME_CONFIG_PATH", cfg_path)
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("STS_TRACE_RUNS_DIR", raising=False)

    p = config.get_trace_runs_dir()
    assert p == tmp_path / "my_traces"

