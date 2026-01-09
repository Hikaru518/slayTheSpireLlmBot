"""LLM configuration dialog (v0.2 T7, v0.3 T8).

This dialog edits and persists LLM settings to `llm_config.json` via config.save_llm_routing_config().

Design notes:
- It is a modal dialog (grab_set).
- Network "Test & Save" runs off the Tk thread and marshals results back via `after()`.
"""

from __future__ import annotations

from dataclasses import replace
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from config import (
    LLMConfig,
    LLMProvider,
    get_llm_config,
    get_llm_routing_config,
    save_llm_routing_config,
)
from llm_client import create_llm_client


_PROVIDERS: list[tuple[str, LLMProvider]] = [
    ("DeepSeek", "deepseek"),
    ("OpenAI", "openai"),
    ("GLM (Zhipu)", "glm"),
    ("Qwen (DashScope)", "qwen"),
]

_DEEPSEEK_MODELS = ["deepseek-chat", "deepseek-reasoner"]
_OPENAI_MODELS = ["gpt-4o-mini", "gpt-4o"]
_GLM_MODELS = [
    "glm-4.7",
    "glm-4.6",
    "glm-4.5",
    "glm-4.5-x",
    "glm-4.5-air",
    "glm-4.5-airx",
    "glm-4-plus",
    "glm-4-long",
]
_QWEN_MODELS = ["qwen-turbo", "qwen-plus", "qwen-max", "qwen3-max-preview"]

_DEFAULT_BASE_URLS: dict[LLMProvider, str] = {
    "deepseek": "https://api.deepseek.com/v1",
    "openai": "https://api.openai.com/v1",
    # GLM OpenAI-compatible base URL (see: https://docs.bigmodel.cn/cn/guide/start/model-overview)
    "glm": "https://open.bigmodel.cn/api/paas/v4",
    # Qwen (DashScope / Model Studio) OpenAI-compatible base URL
    # (Regional alternatives: https://dashscope-intl.aliyuncs.com/compatible-mode/v1
    #  and https://dashscope-us.aliyuncs.com/compatible-mode/v1)
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
}

_DEFAULT_MODELS: dict[LLMProvider, str] = {
    "deepseek": _DEEPSEEK_MODELS[0],
    "openai": _OPENAI_MODELS[0],
    "glm": _GLM_MODELS[0],
    "qwen": _QWEN_MODELS[1],
}

_ROUTING_SCENES: list[str] = [
    "COMBAT",
    "COMBAT_REWARD",
    "MAP",
    "CARD_REWARD",
    "SHOP_SCREEN",
    "EVENT",
    "REST",
]


class ConfigDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_saved: Callable[[LLMConfig], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.title("Configure LLM")
        self.resizable(False, False)
        self.transient(parent)

        self._on_saved = on_saved
        self._busy = False

        # Model (effective config; env vars may override file values, but UI keeps it simple).
        self._initial_cfg = get_llm_config()
        self._initial_routing = get_llm_routing_config()

        # ---- UI state variables ----
        self._provider_var = tk.StringVar(value=self._initial_cfg.provider)
        self._model_var = tk.StringVar(value=self._initial_cfg.model)
        self._temp_var = tk.DoubleVar(value=float(self._initial_cfg.temperature))
        self._max_tokens_var = tk.StringVar(value=str(self._initial_cfg.max_tokens))
        self._base_url_var = tk.StringVar(value=self._initial_cfg.base_url)
        self._timeout_var = tk.StringVar(value=str(self._initial_cfg.timeout_seconds))

        # v0.4: per-provider API keys (Global). These are used when routing switches providers.
        # Back-compat: if only the legacy global api_key exists, prefill the selected provider key.
        initial_provider_keys: dict[LLMProvider, str] = {
            "deepseek": "",
            "openai": "",
            "glm": "",
            "qwen": "",
        }
        try:
            pk = getattr(self._initial_routing, "provider_api_keys", None)
            if isinstance(pk, dict):
                for p in ("deepseek", "openai", "glm", "qwen"):
                    v = pk.get(p)
                    if isinstance(v, str) and v.strip():
                        initial_provider_keys[p] = v.strip()
        except Exception:
            pass
        try:
            legacy_key = (self._initial_cfg.api_key or "").strip()
            if legacy_key and not initial_provider_keys.get(self._initial_cfg.provider):
                initial_provider_keys[self._initial_cfg.provider] = legacy_key
        except Exception:
            pass
        # Extra migration help: if older configs used per-scene api_key overrides, use them to
        # prefill provider keys for their selected providers (if not already set).
        try:
            r = getattr(self._initial_routing, "routing", None)
            if isinstance(r, dict):
                for _scene, ov in r.items():
                    if not isinstance(ov, dict):
                        continue
                    p = ov.get("provider")
                    k = ov.get("api_key")
                    if (
                        isinstance(p, str)
                        and p in ("deepseek", "openai", "glm", "qwen")
                        and isinstance(k, str)
                        and k.strip()
                        and not initial_provider_keys.get(p)  # type: ignore[arg-type]
                    ):
                        initial_provider_keys[p] = k.strip()  # type: ignore[assignment]
        except Exception:
            pass

        self._provider_api_key_vars: dict[LLMProvider, tk.StringVar] = {
            "deepseek": tk.StringVar(value=initial_provider_keys["deepseek"]),
            "openai": tk.StringVar(value=initial_provider_keys["openai"]),
            "glm": tk.StringVar(value=initial_provider_keys["glm"]),
            "qwen": tk.StringVar(value=initial_provider_keys["qwen"]),
        }

        # ---- Layout ----
        root = ttk.Frame(self, padding=(10, 10))
        root.grid(row=0, column=0, sticky="nsew")
        root.columnconfigure(0, weight=1)
        # Let the notebook take the available vertical space in root.
        root.rowconfigure(0, weight=1)

        # Internal mapping: displayed name -> provider value.
        self._provider_name_to_value = {name: value for name, value in _PROVIDERS}

        # Notebook: Global / Routing
        self._notebook = ttk.Notebook(root)
        self._notebook.grid(row=0, column=0, sticky="nsew")

        global_tab = ttk.Frame(self._notebook, padding=(0, 0))
        routing_tab = ttk.Frame(self._notebook, padding=(0, 0))
        self._notebook.add(global_tab, text="Global")
        self._notebook.add(routing_tab, text="Routing")

        # ---------------- Global tab ----------------
        # Ensure global tab content stretches to full notebook width.
        global_tab.columnconfigure(0, weight=1)
        provider_frame = ttk.LabelFrame(global_tab, text="Provider", padding=(8, 6))
        provider_frame.grid(row=0, column=0, sticky="ew")
        provider_frame.columnconfigure(1, weight=1)

        ttk.Label(provider_frame, text="Provider:").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._provider_cb = ttk.Combobox(
            provider_frame,
            values=[name for name, _ in _PROVIDERS],
            state="readonly",
        )
        self._provider_cb.grid(row=0, column=1, sticky="ew", pady=3)
        self._provider_cb.bind("<<ComboboxSelected>>", self._on_provider_changed)
        # Initialize selection
        self._provider_cb.set(self._provider_display_name(self._initial_cfg.provider))

        api_frame = ttk.LabelFrame(global_tab, text="API Keys (per provider)", padding=(8, 6))
        api_frame.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        api_frame.columnconfigure(1, weight=1)

        ttk.Label(api_frame, text="DeepSeek:").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._deepseek_api_entry = ttk.Entry(
            api_frame, textvariable=self._provider_api_key_vars["deepseek"], show="*"
        )
        self._deepseek_api_entry.grid(row=0, column=1, sticky="ew", pady=3)

        ttk.Label(api_frame, text="OpenAI:").grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._openai_api_entry = ttk.Entry(
            api_frame, textvariable=self._provider_api_key_vars["openai"], show="*"
        )
        self._openai_api_entry.grid(row=1, column=1, sticky="ew", pady=3)

        ttk.Label(api_frame, text="GLM:").grid(
            row=2, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._glm_api_entry = ttk.Entry(
            api_frame, textvariable=self._provider_api_key_vars["glm"], show="*"
        )
        self._glm_api_entry.grid(row=2, column=1, sticky="ew", pady=3)

        ttk.Label(api_frame, text="Qwen:").grid(
            row=3, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._qwen_api_entry = ttk.Entry(
            api_frame, textvariable=self._provider_api_key_vars["qwen"], show="*"
        )
        self._qwen_api_entry.grid(row=3, column=1, sticky="ew", pady=3)

        model_frame = ttk.LabelFrame(global_tab, text="Model", padding=(8, 6))
        model_frame.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        model_frame.columnconfigure(1, weight=1)

        ttk.Label(model_frame, text="Model:").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._model_cb = ttk.Combobox(model_frame, textvariable=self._model_var)
        self._model_cb.grid(row=0, column=1, sticky="ew", pady=3)

        params = ttk.LabelFrame(global_tab, text="Parameters", padding=(8, 6))
        params.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        params.columnconfigure(1, weight=1)

        ttk.Label(params, text="Temperature:").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=3
        )
        temp_row = ttk.Frame(params)
        temp_row.grid(row=0, column=1, sticky="ew", pady=3)
        temp_row.columnconfigure(0, weight=1)

        self._temp_scale = ttk.Scale(
            temp_row, from_=0.0, to=2.0, variable=self._temp_var, command=self._on_temp
        )
        self._temp_scale.grid(row=0, column=0, sticky="ew")
        self._temp_label = ttk.Label(temp_row, text=f"{self._temp_var.get():.2f}")
        self._temp_label.grid(row=0, column=1, sticky="e", padx=(8, 0))

        ttk.Label(params, text="Max Tokens:").grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._max_tokens_entry = ttk.Entry(params, textvariable=self._max_tokens_var)
        self._max_tokens_entry.grid(row=1, column=1, sticky="ew", pady=3)

        ttk.Label(params, text="Base URL:").grid(
            row=2, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._base_url_entry = ttk.Entry(params, textvariable=self._base_url_var)
        self._base_url_entry.grid(row=2, column=1, sticky="ew", pady=3)

        ttk.Label(params, text="Timeout (s):").grid(
            row=3, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._timeout_entry = ttk.Entry(params, textvariable=self._timeout_var)
        self._timeout_entry.grid(row=3, column=1, sticky="ew", pady=3)

        self._refresh_model_choices()

        # ---------------- Routing tab ----------------
        routing_tab.columnconfigure(0, weight=1)

        header = ttk.LabelFrame(routing_tab, text="Routing", padding=(8, 6))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Label(
            header,
            text=(
                "Per-scene full override. API key is selected by provider from Global API Keys."
            ),
            foreground="gray",
        ).grid(row=0, column=0, columnspan=2, sticky="w")

        self._test_scene_var = tk.StringVar(value="COMBAT")
        ttk.Label(header, text="Test scene:").grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=(8, 0)
        )
        self._test_scene_cb = ttk.Combobox(
            header,
            values=_ROUTING_SCENES,
            textvariable=self._test_scene_var,
            state="readonly",
        )
        self._test_scene_cb.grid(row=1, column=1, sticky="ew", pady=(8, 0))

        self._test_btn = ttk.Button(header, text="Test", command=self._on_test_only)
        self._test_btn.grid(row=1, column=2, sticky="e", padx=(8, 0), pady=(8, 0))

        self._routing_notebook = ttk.Notebook(routing_tab)
        self._routing_notebook.grid(row=1, column=0, sticky="nsew", pady=(8, 0))

        # Per-scene widgets/state
        self._scene_vars: dict[str, dict[str, tk.Variable]] = {}
        self._scene_model_cbs: dict[str, ttk.Combobox] = {}
        self._scene_provider_cbs: dict[str, ttk.Combobox] = {}

        for scene in _ROUTING_SCENES:
            tab = ttk.Frame(self._routing_notebook, padding=(0, 0))
            self._routing_notebook.add(tab, text=scene)
            tab.columnconfigure(1, weight=1)

            # Load initial effective config for this scene (global + routing file values).
            eff = self._initial_routing.effective_config(scene)

            p_var = tk.StringVar(value=str(eff.provider))
            m_var = tk.StringVar(value=str(eff.model))
            b_var = tk.StringVar(value=str(eff.base_url))
            t_var = tk.DoubleVar(value=float(eff.temperature))
            mt_var = tk.StringVar(value=str(eff.max_tokens))
            to_var = tk.StringVar(value=str(eff.timeout_seconds))
            self._scene_vars[scene] = {
                "provider": p_var,
                "model": m_var,
                "base_url": b_var,
                "temperature": t_var,
                "max_tokens": mt_var,
                "timeout_seconds": to_var,
            }

            row = 0
            lf = ttk.LabelFrame(tab, text=f"{scene} config", padding=(8, 6))
            lf.grid(row=row, column=0, columnspan=2, sticky="ew")
            lf.columnconfigure(1, weight=1)

            ttk.Label(lf, text="Provider:").grid(
                row=0, column=0, sticky="w", padx=(0, 8), pady=3
            )
            provider_cb = ttk.Combobox(
                lf,
                values=[name for name, _ in _PROVIDERS],
                state="readonly",
            )
            provider_cb.grid(row=0, column=1, sticky="ew", pady=3)
            provider_cb.set(self._provider_display_name(eff.provider))
            provider_cb.bind(
                "<<ComboboxSelected>>",
                lambda _evt, s=scene: self._on_scene_provider_changed(s),
            )
            self._scene_provider_cbs[scene] = provider_cb

            ttk.Label(lf, text="Model:").grid(
                row=1, column=0, sticky="w", padx=(0, 8), pady=3
            )
            model_cb = ttk.Combobox(lf, textvariable=m_var)
            model_cb.grid(row=1, column=1, sticky="ew", pady=3)
            self._scene_model_cbs[scene] = model_cb

            ttk.Label(lf, text="Base URL:").grid(
                row=2, column=0, sticky="w", padx=(0, 8), pady=3
            )
            ttk.Entry(lf, textvariable=b_var).grid(
                row=2, column=1, sticky="ew", pady=3
            )

            ttk.Label(lf, text="Temperature:").grid(
                row=3, column=0, sticky="w", padx=(0, 8), pady=3
            )
            ttk.Entry(lf, textvariable=t_var).grid(
                row=3, column=1, sticky="ew", pady=3
            )

            ttk.Label(lf, text="Max Tokens:").grid(
                row=4, column=0, sticky="w", padx=(0, 8), pady=3
            )
            ttk.Entry(lf, textvariable=mt_var).grid(
                row=4, column=1, sticky="ew", pady=3
            )

            ttk.Label(lf, text="Timeout (s):").grid(
                row=5, column=0, sticky="w", padx=(0, 8), pady=3
            )
            ttk.Entry(lf, textvariable=to_var).grid(
                row=5, column=1, sticky="ew", pady=3
            )

            # Configure model list based on provider
            self._refresh_scene_model_choices(scene)

        # Status line + buttons live outside tabs (bottom of dialog)
        self._status = ttk.Label(root, text="", foreground="gray")
        self._status.grid(row=1, column=0, sticky="w", pady=(8, 0))

        btns = ttk.Frame(root)
        btns.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        btns.columnconfigure(0, weight=1)

        self._save_btn = ttk.Button(btns, text="Save", command=self._on_save)
        self._test_save_btn = ttk.Button(
            btns, text="Test & Save", command=self._on_test_save
        )
        self._reset_btn = ttk.Button(
            btns, text="Reset to Defaults", command=self._on_reset
        )
        self._cancel_btn = ttk.Button(btns, text="Cancel", command=self._on_cancel)

        self._save_btn.grid(row=0, column=0, sticky="w")
        self._test_save_btn.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self._reset_btn.grid(row=0, column=2, sticky="e", padx=(8, 0))
        self._cancel_btn.grid(row=0, column=3, sticky="e", padx=(8, 0))

        # Modal behavior
        try:
            self.grab_set()
        except Exception:
            pass
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.after(0, self._deepseek_api_entry.focus_set)

    # ---- UI helpers ----
    def _provider_display_name(self, provider: LLMProvider) -> str:
        for name, value in _PROVIDERS:
            if value == provider:
                return name
        return _PROVIDERS[0][0]

    def _selected_provider(self) -> LLMProvider:
        name = self._provider_cb.get()
        return self._provider_name_to_value.get(name, "deepseek")

    def _on_provider_changed(self, _evt: tk.Event) -> None:
        prev_provider = self._provider_var.get() or "deepseek"
        self._provider_var.set(self._selected_provider())
        new_provider = self._provider_var.get() or "deepseek"

        # If base_url/model still equals the previous provider defaults, auto-switch to new defaults.
        try:
            if self._base_url_var.get().strip() == _DEFAULT_BASE_URLS.get(  # type: ignore[arg-type]
                prev_provider, ""
            ):
                self._base_url_var.set(_DEFAULT_BASE_URLS.get(new_provider, ""))
        except Exception:
            pass
        try:
            if self._model_var.get().strip() == _DEFAULT_MODELS.get(  # type: ignore[arg-type]
                prev_provider, ""
            ):
                self._model_var.set(_DEFAULT_MODELS.get(new_provider, ""))
        except Exception:
            pass

        self._refresh_model_choices()

    def _refresh_model_choices(self) -> None:
        provider = self._selected_provider()
        if provider == "deepseek":
            self._model_cb.configure(values=_DEEPSEEK_MODELS)
            if self._model_var.get().strip() == "":
                self._model_var.set(_DEEPSEEK_MODELS[0])
        elif provider == "openai":
            self._model_cb.configure(values=_OPENAI_MODELS)
            if self._model_var.get().strip() == "":
                self._model_var.set(_OPENAI_MODELS[0])
        elif provider == "glm":
            self._model_cb.configure(values=_GLM_MODELS)
            if self._model_var.get().strip() == "":
                self._model_var.set(_GLM_MODELS[0])
        elif provider == "qwen":
            self._model_cb.configure(values=_QWEN_MODELS)
            if self._model_var.get().strip() == "":
                self._model_var.set(_QWEN_MODELS[0])
        else:
            # Reserved providers: allow free-form, but no official list yet.
            self._model_cb.configure(values=[])

    def _scene_selected_provider(self, scene: str) -> LLMProvider:
        cb = self._scene_provider_cbs.get(scene)
        if cb is None:
            return "deepseek"
        name = cb.get()
        return self._provider_name_to_value.get(name, "deepseek")

    def _on_scene_provider_changed(self, scene: str) -> None:
        vars = self._scene_vars.get(scene)
        if not vars:
            return
        prev_provider = str(vars["provider"].get() or "deepseek")
        new_provider = self._scene_selected_provider(scene)
        vars["provider"].set(new_provider)

        # Auto-switch base_url/model if still equals previous provider defaults.
        try:
            if str(vars["base_url"].get()).strip() == _DEFAULT_BASE_URLS.get(  # type: ignore[arg-type]
                prev_provider, ""
            ):
                vars["base_url"].set(_DEFAULT_BASE_URLS.get(new_provider, ""))
        except Exception:
            pass
        try:
            if str(vars["model"].get()).strip() == _DEFAULT_MODELS.get(  # type: ignore[arg-type]
                prev_provider, ""
            ):
                vars["model"].set(_DEFAULT_MODELS.get(new_provider, ""))
        except Exception:
            pass

        self._refresh_scene_model_choices(scene)

    def _refresh_scene_model_choices(self, scene: str) -> None:
        cb = self._scene_model_cbs.get(scene)
        vars = self._scene_vars.get(scene)
        if cb is None or not vars:
            return
        provider = self._scene_selected_provider(scene)
        if provider == "deepseek":
            cb.configure(values=_DEEPSEEK_MODELS)
            if str(vars["model"].get()).strip() == "":
                vars["model"].set(_DEEPSEEK_MODELS[0])
        elif provider == "openai":
            cb.configure(values=_OPENAI_MODELS)
            if str(vars["model"].get()).strip() == "":
                vars["model"].set(_OPENAI_MODELS[0])
        elif provider == "glm":
            cb.configure(values=_GLM_MODELS)
            if str(vars["model"].get()).strip() == "":
                vars["model"].set(_GLM_MODELS[0])
        elif provider == "qwen":
            cb.configure(values=_QWEN_MODELS)
            if str(vars["model"].get()).strip() == "":
                vars["model"].set(_QWEN_MODELS[0])
        else:
            cb.configure(values=[])

    def _on_temp(self, _value: str) -> None:
        try:
            self._temp_label.configure(text=f"{self._temp_var.get():.2f}")
        except Exception:
            pass

    def _set_busy(self, busy: bool, msg: str = "") -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        for b in (
            self._save_btn,
            self._test_btn,
            self._test_save_btn,
            self._reset_btn,
            self._cancel_btn,
        ):
            b.configure(state=state)
        self._status.configure(text=msg)

    # ---- Model building + validation ----
    def _build_global_config(self) -> tuple[LLMConfig | None, str | None]:
        provider = self._selected_provider()

        # Collect provider->api_key mapping.
        provider_api_keys: dict[LLMProvider, str] = {
            "deepseek": self._provider_api_key_vars["deepseek"].get().strip(),
            "openai": self._provider_api_key_vars["openai"].get().strip(),
            "glm": self._provider_api_key_vars["glm"].get().strip(),
            "qwen": self._provider_api_key_vars["qwen"].get().strip(),
        }
        # For back-compat: global_config.api_key remains, but is derived from selected provider's key.
        api_key = provider_api_keys.get(provider, "").strip()
        model = self._model_var.get().strip()
        base_url = self._base_url_var.get().strip()

        # Validation
        if not api_key:
            return None, f"API Key for provider {provider} must not be empty."
        if provider == "openai" and not api_key.startswith("sk-"):
            # Not hard-fail; but warn.
            pass
        if provider == "deepseek" and model and model not in _DEEPSEEK_MODELS:
            return None, f"Model must be one of: {', '.join(_DEEPSEEK_MODELS)}"
        if not model:
            return None, "Model must not be empty."
        if not base_url:
            return None, "Base URL must not be empty."

        try:
            max_tokens = int(self._max_tokens_var.get().strip())
            if max_tokens <= 0:
                return None, "Max Tokens must be a positive integer."
        except Exception:
            return None, "Max Tokens must be an integer."

        try:
            timeout_seconds = float(self._timeout_var.get().strip())
            if timeout_seconds <= 0:
                return None, "Timeout must be a positive number."
        except Exception:
            return None, "Timeout must be a number."

        temp = float(self._temp_var.get())
        if temp < 0.0 or temp > 2.0:
            return None, "Temperature must be in range 0.0 - 2.0."

        cfg = replace(
            LLMConfig(),
            provider=provider,
            api_key=api_key,
            model=model,
            temperature=temp,
            max_tokens=max_tokens,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
        )
        return cfg, None

    def _build_routing_dict(self) -> tuple[dict[str, object] | None, str | None]:
        """Build routing dict (v0.3 schema) from UI variables (full override per scene)."""
        routing: dict[str, object] = {}
        for scene in _ROUTING_SCENES:
            vars = self._scene_vars.get(scene)
            if not vars:
                return None, f"Missing routing UI state for scene: {scene}"

            provider = str(vars["provider"].get() or "").strip()
            model = str(vars["model"].get() or "").strip()
            base_url = str(vars["base_url"].get() or "").strip()
            try:
                temperature = float(vars["temperature"].get())  # type: ignore[arg-type]
            except Exception:
                return None, f"{scene}: Temperature must be a number."
            try:
                max_tokens = int(str(vars["max_tokens"].get()).strip())
                if max_tokens <= 0:
                    return None, f"{scene}: Max Tokens must be a positive integer."
            except Exception:
                return None, f"{scene}: Max Tokens must be an integer."
            try:
                timeout_seconds = float(str(vars["timeout_seconds"].get()).strip())
                if timeout_seconds <= 0:
                    return None, f"{scene}: Timeout must be a positive number."
            except Exception:
                return None, f"{scene}: Timeout must be a number."

            if provider not in ("deepseek", "openai", "glm", "qwen"):
                return None, f"{scene}: Provider must be one of deepseek/openai/glm/qwen."
            if not model:
                return None, f"{scene}: Model must not be empty."
            if not base_url:
                return None, f"{scene}: Base URL must not be empty."

            entry: dict[str, object] = {
                "provider": provider,
                "model": model,
                "base_url": base_url,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "timeout_seconds": timeout_seconds,
            }
            routing[scene] = entry
        return routing, None

    def _build_routing_config(self) -> tuple[object | None, str | None]:
        """Build a v0.4 routing config object for persistence."""
        global_cfg, err = self._build_global_config()
        if err is not None or global_cfg is None:
            return None, err
        routing, err2 = self._build_routing_dict()
        if err2 is not None or routing is None:
            return None, err2
        from config import LLMRoutingConfig  # local import to keep UI import surface small

        # Validate provider keys against providers actually used.
        provider_keys: dict[LLMProvider, str] = {
            "deepseek": self._provider_api_key_vars["deepseek"].get().strip(),
            "openai": self._provider_api_key_vars["openai"].get().strip(),
            "glm": self._provider_api_key_vars["glm"].get().strip(),
            "qwen": self._provider_api_key_vars["qwen"].get().strip(),
        }
        used: set[str] = {str(global_cfg.provider)}
        for _scene, ov in routing.items():
            if isinstance(ov, dict):
                p = ov.get("provider")
                if isinstance(p, str) and p.strip():
                    used.add(p.strip().lower())
        missing = [
            p
            for p in sorted(used)
            if p in ("deepseek", "openai", "glm", "qwen") and not provider_keys.get(p)  # type: ignore[arg-type]
        ]
        if missing:
            return None, f"Missing API key for provider(s): {', '.join(missing)}"

        # Persist global api_key as the selected provider's key (back-compat),
        # and persist provider_api_keys for routing.
        return (
            LLMRoutingConfig(
                global_config=global_cfg, routing=routing, provider_api_keys=provider_keys
            ),
            None,
        )

    # ---- Actions ----
    def _on_cancel(self) -> None:
        self.destroy()

    def _on_reset(self) -> None:
        base = LLMConfig()
        self._provider_cb.set(self._provider_display_name(base.provider))
        self._provider_var.set(base.provider)
        for p in ("deepseek", "openai", "glm", "qwen"):
            try:
                self._provider_api_key_vars[p].set("")
            except Exception:
                pass
        self._model_var.set(base.model)
        self._temp_var.set(float(base.temperature))
        self._max_tokens_var.set(str(base.max_tokens))
        self._base_url_var.set(base.base_url)
        self._timeout_var.set(str(base.timeout_seconds))
        self._refresh_model_choices()
        # Reset routing scenes to match global defaults (full override UI).
        for scene in _ROUTING_SCENES:
            vars = self._scene_vars.get(scene)
            cb = self._scene_provider_cbs.get(scene)
            if not vars or cb is None:
                continue
            cb.set(self._provider_display_name(base.provider))
            vars["provider"].set(base.provider)
            vars["model"].set(base.model)
            vars["base_url"].set(base.base_url)
            vars["temperature"].set(float(base.temperature))
            vars["max_tokens"].set(str(base.max_tokens))
            vars["timeout_seconds"].set(str(base.timeout_seconds))
            self._refresh_scene_model_choices(scene)
        self._status.configure(text="Reset to defaults (not saved).")

    def _persist_and_close(self, routing_cfg: object) -> None:
        # routing_cfg is a config.LLMRoutingConfig instance (built by _build_routing_config)
        save_llm_routing_config(routing_cfg)  # type: ignore[arg-type]
        if self._on_saved is not None:
            try:
                self._on_saved(routing_cfg)  # type: ignore[arg-type]
            except Exception:
                pass
        self.destroy()

    def _on_save(self) -> None:
        routing_cfg, err = self._build_routing_config()
        if err is not None or routing_cfg is None:
            messagebox.showerror("Invalid config", err or "Invalid configuration.")
            return
        self._persist_and_close(routing_cfg)

    def _on_test_save(self) -> None:
        routing_cfg, err = self._build_routing_config()
        if err is not None or routing_cfg is None:
            messagebox.showerror("Invalid config", err or "Invalid configuration.")
            return

        # Pick effective config for the chosen test scene.
        test_scene = self._test_scene_var.get().strip().upper() or "COMBAT"
        try:
            eff_cfg = routing_cfg.effective_config(test_scene)  # type: ignore[union-attr]
        except Exception:
            eff_cfg = None
        if eff_cfg is None:
            messagebox.showerror("Invalid config", f"Failed to build effective config for {test_scene}.")
            return

        self._set_busy(True, "Testing LLM connection...")

        def worker() -> None:
            ok = False
            msg = ""
            try:
                client = create_llm_client(eff_cfg)
                # Keep the test prompt very small.
                prompt = (
                    "Return a JSON object with keys action and reason. "
                    'Respond exactly: {"action":"WAIT","reason":"ok"}'
                )
                action, reason = client.generate_suggestion(prompt)
                bad = (
                    "authentication failed" in reason.lower()
                    or "rate limited" in reason.lower()
                    or "llm error" in reason.lower()
                    or "request failed" in reason.lower()
                    or "timed out" in reason.lower()
                    or "missing" in reason.lower()
                )
                if bad:
                    ok = False
                    msg = reason or "LLM test failed."
                else:
                    ok = True
                    msg = f"LLM test ok (action={action})."
            except Exception as e:
                ok = False
                msg = str(e)

            def on_done() -> None:
                self._set_busy(False, msg if ok else f"Test failed: {msg}")
                if ok:
                    self._persist_and_close(routing_cfg)

            try:
                self.after(0, on_done)
            except Exception:
                # Dialog already closed; ignore.
                pass

        t = threading.Thread(target=worker, name="LLMConfigTest", daemon=True)
        t.start()

    def _on_test_only(self) -> None:
        """Test the selected scene config without saving."""
        routing_cfg, err = self._build_routing_config()
        if err is not None or routing_cfg is None:
            messagebox.showerror("Invalid config", err or "Invalid configuration.")
            return

        test_scene = self._test_scene_var.get().strip().upper() or "COMBAT"
        try:
            eff_cfg = routing_cfg.effective_config(test_scene)  # type: ignore[union-attr]
        except Exception:
            eff_cfg = None
        if eff_cfg is None:
            messagebox.showerror(
                "Invalid config", f"Failed to build effective config for {test_scene}."
            )
            return

        self._set_busy(True, f"Testing LLM connection ({test_scene})...")

        def worker() -> None:
            ok = False
            msg = ""
            try:
                client = create_llm_client(eff_cfg)
                prompt = (
                    "Return a JSON object with keys action and reason. "
                    'Respond exactly: {"action":"WAIT","reason":"ok"}'
                )
                action, reason = client.generate_suggestion(prompt)
                bad = (
                    "authentication failed" in reason.lower()
                    or "rate limited" in reason.lower()
                    or "llm error" in reason.lower()
                    or "request failed" in reason.lower()
                    or "timed out" in reason.lower()
                    or "missing" in reason.lower()
                )
                if bad:
                    ok = False
                    msg = reason or "LLM test failed."
                else:
                    ok = True
                    msg = f"LLM test ok (action={action})."
            except Exception as e:
                ok = False
                msg = str(e)

            def on_done() -> None:
                self._set_busy(False, msg if ok else f"Test failed: {msg}")

            try:
                self.after(0, on_done)
            except Exception:
                pass

        t = threading.Thread(target=worker, name="LLMConfigTestOnly", daemon=True)
        t.start()


__all__ = ["ConfigDialog"]
