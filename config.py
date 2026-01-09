"""Project-wide configuration defaults."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
from typing import Literal, Mapping, TypedDict, cast

# Directory to store command log files.
# IMPORTANT: anchor to project root; do NOT rely on process cwd (CommunicationMod may
# launch Python with a different working directory).
COMMAND_LOG_DIR: Path = Path(__file__).resolve().parent / "command_logs"
# File name for command log entries. Appended in command_input.
COMMAND_LOG_FILE: str = "commands.log"

# Directory to store bot runtime logs (stderr/file/GUI queue share the same source).
# IMPORTANT: anchor to project root; do NOT rely on process cwd.
BOT_LOG_DIR: Path = Path(__file__).resolve().parent / "llm_slay_the_spire_log"

LLMProvider = Literal["deepseek", "openai", "glm", "qwen"]

logger = logging.getLogger(__name__)

# Local (optional) config file used by GUI + manual testing.
LLM_CONFIG_PATH: Path = Path(__file__).resolve().parent / "llm_config.json"

# Project root (anchored to this file's directory; do NOT rely on process cwd, since
# CommunicationMod may launch Python with a different working directory).
PROJECT_ROOT: Path = Path(__file__).resolve().parent

# Optional runtime config (local; no secrets; not committed).
RUNTIME_CONFIG_PATH: Path = PROJECT_ROOT / "runtime_config.json"

# v0.3 T1: structured trace directory (default: repo_root/trace_runs).
_DEFAULT_TRACE_RUNS_DIR: Path = PROJECT_ROOT / "trace_runs"


def _parse_bool_env(value: str | None, *, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    v = value.strip().lower()
    if v in ("1", "true", "yes", "y", "on"):
        return True
    if v in ("0", "false", "no", "n", "off"):
        return False
    return default


def _load_runtime_config_file() -> dict[str, object]:
    """Load optional runtime config from `runtime_config.json` (same folder as config.py).

    This file is intended for local runtime toggles (no secrets). It should not be committed.
    """
    if not RUNTIME_CONFIG_PATH.exists():
        return {}
    try:
        with RUNTIME_CONFIG_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            logger.warning(
                "runtime_config.json must be a JSON object (got %s)",
                type(data).__name__,
            )
            return {}
        return data  # type: ignore[return-value]
    except Exception as e:
        logger.warning("Failed to load runtime_config.json: %s", e)
        return {}


def get_trace_enabled() -> bool:
    """Return whether structured trace is enabled.

    Precedence (highest to lowest):
    - env: STS_TRACE_ENABLED
    - runtime_config.json: trace_enabled
    - default: True
    """
    file_cfg = _load_runtime_config_file()
    base = True
    v = file_cfg.get("trace_enabled")
    if isinstance(v, bool):
        base = v
    elif isinstance(v, str):
        base = _parse_bool_env(v, default=base)
    return _parse_bool_env(os.getenv("STS_TRACE_ENABLED"), default=base)


def get_trace_runs_dir() -> Path:
    """Return trace root directory.

    Precedence (highest to lowest):
    - env: STS_TRACE_RUNS_DIR
    - runtime_config.json: trace_runs_dir
    - default: repo_root/trace_runs

    Notes:
    - If configured path is relative, it is resolved relative to PROJECT_ROOT.
    """
    # Env override
    env_dir = os.getenv("STS_TRACE_RUNS_DIR")
    if isinstance(env_dir, str) and env_dir.strip():
        p = Path(env_dir.strip())
        return p if p.is_absolute() else (PROJECT_ROOT / p)

    file_cfg = _load_runtime_config_file()
    v = file_cfg.get("trace_runs_dir")
    if isinstance(v, str) and v.strip():
        p = Path(v.strip())
        return p if p.is_absolute() else (PROJECT_ROOT / p)

    return _DEFAULT_TRACE_RUNS_DIR


# Back-compat module-level constants (computed once at import time).
TRACE_ENABLED: bool = get_trace_enabled()
TRACE_RUNS_DIR: Path = get_trace_runs_dir()


@dataclass(frozen=True)
class LLMConfig:
    """LLM client configuration (v0.2 T2).

    Notes:
    - v0.2 stores secrets in plaintext configuration (no secrets manager).
    - For developer convenience, environment variables override defaults.
    """

    provider: LLMProvider = "deepseek"
    api_key: str | None = None
    model: str = "deepseek-chat"  # also supports "deepseek-reasoner"
    temperature: float = 0.2
    max_tokens: int = 512
    base_url: str = "https://api.deepseek.com/v1"
    timeout_seconds: float = 180.0


class LLMRoutingOverrides(TypedDict, total=False):
    provider: str
    api_key: str
    model: str
    base_url: str
    temperature: float
    max_tokens: int
    timeout_seconds: float


@dataclass(frozen=True)
class LLMRoutingConfig:
    """v0.3 routing config: global defaults + per-scene overrides."""

    global_config: LLMConfig
    routing: dict[str, LLMRoutingOverrides]
    # v0.4: provider->api_key mapping (used when routing switches providers).
    provider_api_keys: dict[LLMProvider, str] = field(default_factory=dict)

    def effective_config(self, scene: str | None) -> LLMConfig:
        """Return effective config for a scene (global + routing overrides)."""
        if scene is None:
            return self.global_config
        key = str(scene).strip().upper()
        overrides = self.routing.get(key)
        if not overrides:
            return self.global_config

        base = self.global_config
        provider = _parse_provider(overrides.get("provider"), default=base.provider)

        # API key resolution order:
        # 1) explicit per-scene override (back-compat)
        # 2) provider_api_keys mapping for the selected provider
        # 3) global default api_key
        api_key: str | None = None
        if isinstance(overrides.get("api_key"), str) and overrides.get("api_key").strip():
            api_key = overrides.get("api_key").strip()
        else:
            try:
                mapped = self.provider_api_keys.get(provider)
                if isinstance(mapped, str) and mapped.strip():
                    api_key = mapped.strip()
            except Exception:
                api_key = None
        if api_key is None or not str(api_key).strip():
            api_key = base.api_key
        model = (
            overrides.get("model").strip()
            if isinstance(overrides.get("model"), str)
            and overrides.get("model").strip()
            else base.model
        )
        base_url = (
            overrides.get("base_url").strip()
            if isinstance(overrides.get("base_url"), str)
            and overrides.get("base_url").strip()
            else base.base_url
        )

        temperature = (
            float(overrides["temperature"])
            if "temperature" in overrides and overrides["temperature"] is not None
            else base.temperature
        )
        max_tokens = (
            int(overrides["max_tokens"])
            if "max_tokens" in overrides and overrides["max_tokens"] is not None
            else base.max_tokens
        )
        timeout_seconds = (
            float(overrides["timeout_seconds"])
            if "timeout_seconds" in overrides
            and overrides["timeout_seconds"] is not None
            else base.timeout_seconds
        )

        return LLMConfig(
            provider=provider,
            api_key=api_key,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
        )


def _parse_int_env(value: str | None, *, default: int) -> int:
    if value is None or value.strip() == "":
        return default
    try:
        return int(value)
    except Exception:
        return default


def _parse_float_env(value: str | None, *, default: float) -> float:
    if value is None or value.strip() == "":
        return default
    try:
        return float(value)
    except Exception:
        return default


def _load_llm_config_file() -> dict[str, object]:
    """Load optional local LLM config from `llm_config.json` (same folder as this file).

    This file is intended for manual testing / local usage and should not be committed.
    """

    if not LLM_CONFIG_PATH.exists():
        return {}

    with LLM_CONFIG_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(
            f"llm_config.json must be a JSON object (got {type(data).__name__})"
        )

    # v0.3 schema (strict): if config file exists, it must include routing.
    routing = data.get("routing")
    if not isinstance(routing, dict):
        raise ValueError(
            "llm_config.json must include a 'routing' object (v0.3 schema)"
        )

    return data  # type: ignore[return-value]


def save_llm_config(config: LLMConfig) -> None:
    """Persist LLM config to `llm_config.json` (v0.3 schema; strict).

    Notes:
    - This is a local dev convenience; it is intentionally simple/plaintext.
    - Environment variables still override at runtime; saving updates the file only.
    """
    if not isinstance(config, LLMConfig):
        raise TypeError("config must be an LLMConfig")

    # Note: v0.3 requires routing to exist. T8 will later allow editing per-scene routing
    # from the GUI; until then we write a default routing that equals the global config.
    routing: dict[str, object] = {
        "COMBAT": {
            "provider": config.provider,
            "model": config.model,
            "base_url": config.base_url,
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "timeout_seconds": config.timeout_seconds,
        },
        "COMBAT_REWARD": {
            "provider": config.provider,
            "model": config.model,
            "base_url": config.base_url,
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "timeout_seconds": config.timeout_seconds,
        },
        "MAP": {
            "provider": config.provider,
            "model": config.model,
            "base_url": config.base_url,
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "timeout_seconds": config.timeout_seconds,
        },
    }

    data: dict[str, object] = {
        "provider": config.provider,
        "api_key": config.api_key or "",
        "model": config.model,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "base_url": config.base_url,
        "timeout_seconds": config.timeout_seconds,
        "routing": routing,
    }
    _write_llm_config_data(data)


def _write_llm_config_data(data: Mapping[str, object]) -> None:
    """Write llm_config.json data (best-effort, logged on failure)."""
    try:
        with LLM_CONFIG_PATH.open("w", encoding="utf-8") as f:
            json.dump(dict(data), f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
    except Exception as e:
        logger.warning("Failed to save llm_config.json: %s", e)
        raise


def save_llm_routing_config(config: "LLMRoutingConfig") -> None:
    """Persist v0.3 routing config (global + per-scene overrides) to llm_config.json.

    Notes:
    - API key is stored only at global level; routing entries do NOT carry secrets.
    - `routing` keys are normalized to uppercase on write for consistency.
    """
    if not isinstance(config, LLMRoutingConfig):
        raise TypeError("config must be an LLMRoutingConfig")

    gc = config.global_config

    # v0.4: provider->api_key mapping (omit empty)
    api_keys: dict[str, str] = {}
    try:
        for p, k in (config.provider_api_keys or {}).items():
            if p in ("deepseek", "openai", "glm", "qwen") and isinstance(k, str) and k.strip():
                api_keys[str(p)] = k.strip()
    except Exception:
        api_keys = {}

    routing: dict[str, object] = {}
    for k, v in (config.routing or {}).items():
        if not isinstance(k, str) or not k.strip():
            continue
        if not isinstance(v, dict):
            continue
        routing[k.strip().upper()] = dict(v)

    data: dict[str, object] = {
        "provider": gc.provider,
        "api_key": gc.api_key or "",
        "model": gc.model,
        "temperature": gc.temperature,
        "max_tokens": gc.max_tokens,
        "base_url": gc.base_url,
        "timeout_seconds": gc.timeout_seconds,
        "routing": routing,
        "api_keys": api_keys,
    }
    _write_llm_config_data(data)


def _parse_provider(value: object | None, *, default: LLMProvider) -> LLMProvider:
    if not isinstance(value, str):
        return default
    v = value.strip().lower()
    if v in ("deepseek", "openai", "glm", "qwen"):
        return v  # type: ignore[return-value]
    return default


def get_llm_config() -> LLMConfig:
    """Return the effective LLM configuration.

    Local config file (optional):
    - slayTheSpireLlmBot/llm_config.json (JSON object)

    Environment variables (optional):
    - STS_LLM_PROVIDER: deepseek|openai|glm|qwen
    - STS_LLM_API_KEY: provider API key
    - STS_LLM_MODEL
    - STS_LLM_TEMPERATURE
    - STS_LLM_MAX_TOKENS
    - STS_LLM_BASE_URL
    - STS_LLM_TIMEOUT_SECONDS

    Notes:
    - This project supports multiple providers/models via STS_LLM_PROVIDER / STS_LLM_BASE_URL / STS_LLM_MODEL.
    - We intentionally do not support provider-specific API key environment variables (e.g. OPENAI_API_KEY).
      Use the unified STS_LLM_API_KEY (or set api_key in llm_config.json) to keep the config surface consistent.
    """

    base = LLMConfig()
    file_cfg = _load_llm_config_file()

    provider: LLMProvider = _parse_provider(
        file_cfg.get("provider"), default=base.provider
    )
    provider = _parse_provider(os.getenv("STS_LLM_PROVIDER"), default=provider)

    # API key precedence:
    # - env STS_LLM_API_KEY
    # - file api_key (legacy/global default)
    # - file api_keys[provider] (v0.4 provider map)
    api_key: str | None = os.getenv("STS_LLM_API_KEY")
    if api_key is None or not str(api_key).strip():
        v = file_cfg.get("api_key")
        if isinstance(v, str) and v.strip():
            api_key = v.strip()
    if api_key is None or not str(api_key).strip():
        m = file_cfg.get("api_keys")
        if isinstance(m, dict):
            pv = m.get(provider)
            if isinstance(pv, str) and pv.strip():
                api_key = pv.strip()
    if api_key is None or not str(api_key).strip():
        api_key = base.api_key

    model = os.getenv("STS_LLM_MODEL") or (
        file_cfg.get("model") if isinstance(file_cfg.get("model"), str) else base.model
    )
    temperature = _parse_float_env(
        os.getenv("STS_LLM_TEMPERATURE"),
        default=_parse_float_env(
            str(file_cfg.get("temperature")) if "temperature" in file_cfg else None,
            default=base.temperature,
        ),
    )
    max_tokens = _parse_int_env(
        os.getenv("STS_LLM_MAX_TOKENS"),
        default=_parse_int_env(
            str(file_cfg.get("max_tokens")) if "max_tokens" in file_cfg else None,
            default=base.max_tokens,
        ),
    )
    base_url = os.getenv("STS_LLM_BASE_URL") or (
        file_cfg.get("base_url")
        if isinstance(file_cfg.get("base_url"), str)
        else base.base_url
    )
    timeout_seconds = _parse_float_env(
        os.getenv("STS_LLM_TIMEOUT_SECONDS"),
        default=_parse_float_env(
            (
                str(file_cfg.get("timeout_seconds"))
                if "timeout_seconds" in file_cfg
                else None
            ),
            default=base.timeout_seconds,
        ),
    )

    return LLMConfig(
        provider=provider,
        api_key=api_key,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        base_url=base_url,
        timeout_seconds=timeout_seconds,
    )


def get_llm_routing_config() -> LLMRoutingConfig:
    """Return v0.3 routing config (strict).

    - If llm_config.json is missing, routing defaults to empty (global only).
    - If llm_config.json exists, it must include a 'routing' object (v0.3 schema), or this raises.
    - Environment variables override only the global defaults, not routing entries.
    """
    global_cfg = get_llm_config()

    if not LLM_CONFIG_PATH.exists():
        return LLMRoutingConfig(global_config=global_cfg, routing={})

    file_cfg = _load_llm_config_file()
    routing_obj = file_cfg.get("routing")
    if not isinstance(routing_obj, dict):
        # Should be unreachable due to strict loader.
        raise ValueError("llm_config.json routing must be an object")

    routing: dict[str, LLMRoutingOverrides] = {}
    for k, v in routing_obj.items():
        if not isinstance(k, str):
            continue
        if not isinstance(v, dict):
            continue
        routing[k.strip().upper()] = cast(LLMRoutingOverrides, v)

    provider_api_keys: dict[LLMProvider, str] = {}
    api_keys_obj = file_cfg.get("api_keys")
    if isinstance(api_keys_obj, dict):
        for p in ("deepseek", "openai", "glm", "qwen"):
            v = api_keys_obj.get(p)
            if isinstance(v, str) and v.strip():
                provider_api_keys[p] = v.strip()  # type: ignore[assignment]

    return LLMRoutingConfig(
        global_config=global_cfg, routing=routing, provider_api_keys=provider_api_keys
    )


__all__ = [
    "BOT_LOG_DIR",
    "COMMAND_LOG_DIR",
    "COMMAND_LOG_FILE",
    "LLM_CONFIG_PATH",
    "PROJECT_ROOT",
    "RUNTIME_CONFIG_PATH",
    "LLMConfig",
    "LLMProvider",
    "LLMRoutingConfig",
    "get_llm_config",
    "get_llm_routing_config",
    "get_trace_enabled",
    "get_trace_runs_dir",
    "save_llm_config",
    "save_llm_routing_config",
    "TRACE_ENABLED",
    "TRACE_RUNS_DIR",
]
