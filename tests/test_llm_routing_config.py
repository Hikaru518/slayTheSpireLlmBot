from __future__ import annotations

from pathlib import Path
import sys

import pytest

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))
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


def test_save_and_load_llm_routing_config_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear_llm_env(monkeypatch)

    cfg_path = tmp_path / "llm_config.json"
    monkeypatch.setattr(config, "LLM_CONFIG_PATH", cfg_path)

    global_cfg = config.LLMConfig(
        provider="deepseek",
        api_key="k",
        model="deepseek-chat",
        temperature=0.2,
        max_tokens=512,
        base_url="https://api.deepseek.com/v1",
        timeout_seconds=180.0,
    )

    routing = {
        # Deliberately different per scene
        "COMBAT": {
            "provider": "deepseek",
            "model": "deepseek-reasoner",
            "base_url": "https://api.deepseek.com/v1",
            "temperature": 0.1,
            "max_tokens": 256,
            "timeout_seconds": 120.0,
        },
        "MAP": {
            "provider": "qwen",
            "model": "qwen-plus",
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "temperature": 0.0,
            "max_tokens": 1024,
            "timeout_seconds": 60.0,
        },
    }
    routing_cfg = config.LLMRoutingConfig(
        global_config=global_cfg,
        routing=routing,
        provider_api_keys={"qwen": "k_map"},
    )

    config.save_llm_routing_config(routing_cfg)
    assert cfg_path.exists()

    loaded = config.get_llm_routing_config()
    assert isinstance(loaded, config.LLMRoutingConfig)
    assert "COMBAT" in loaded.routing
    assert "MAP" in loaded.routing

    eff_combat = loaded.effective_config("COMBAT")
    eff_map = loaded.effective_config("MAP")

    assert eff_combat.model == "deepseek-reasoner"
    assert eff_map.model == "qwen-plus"
    assert eff_combat.provider != eff_map.provider
    assert eff_combat.base_url != eff_map.base_url
    # API key comes from provider_api_keys when routing switches providers.
    assert eff_combat.api_key == "k"
    assert eff_map.api_key == "k_map"

