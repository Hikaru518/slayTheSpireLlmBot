from __future__ import annotations

from pathlib import Path

import pytest

import config


def _clear_llm_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for k in (
        "STS_LLM_PROVIDER",
        "STS_LLM_API_KEY",
        "STS_LLM_MODEL",
        "STS_LLM_TEMPERATURE",
        "STS_LLM_MAX_TOKENS",
        "STS_LLM_BASE_URL",
        "STS_LLM_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(k, raising=False)


def test_get_llm_config_accepts_qwen_provider(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_llm_env(monkeypatch)

    # Avoid depending on any real local llm_config.json.
    monkeypatch.setattr(config, "LLM_CONFIG_PATH", tmp_path / "llm_config.json")

    monkeypatch.setenv("STS_LLM_PROVIDER", "qwen")
    cfg = config.get_llm_config()
    assert cfg.provider == "qwen"

