"""LLM configuration dialog (v0.2 T7).

This dialog edits and persists LLM settings to `llm_config.json` via config.save_llm_config().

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

from config import LLMConfig, LLMProvider, get_llm_config, save_llm_config
from llm_client import create_llm_client


_PROVIDERS: list[tuple[str, LLMProvider]] = [
    ("DeepSeek", "deepseek"),
    ("OpenAI", "openai"),
    ("GLM (Zhipu)", "glm"),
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

_DEFAULT_BASE_URLS: dict[LLMProvider, str] = {
    "deepseek": "https://api.deepseek.com/v1",
    "openai": "https://api.openai.com/v1",
    # GLM OpenAI-compatible base URL (see: https://docs.bigmodel.cn/cn/guide/start/model-overview)
    "glm": "https://open.bigmodel.cn/api/paas/v4",
}

_DEFAULT_MODELS: dict[LLMProvider, str] = {
    "deepseek": _DEEPSEEK_MODELS[0],
    "openai": _OPENAI_MODELS[0],
    "glm": _GLM_MODELS[0],
}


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

        # ---- UI state variables ----
        self._provider_var = tk.StringVar(value=self._initial_cfg.provider)
        self._api_key_var = tk.StringVar(value=self._initial_cfg.api_key or "")
        self._model_var = tk.StringVar(value=self._initial_cfg.model)
        self._temp_var = tk.DoubleVar(value=float(self._initial_cfg.temperature))
        self._max_tokens_var = tk.StringVar(value=str(self._initial_cfg.max_tokens))
        self._base_url_var = tk.StringVar(value=self._initial_cfg.base_url)
        self._timeout_var = tk.StringVar(value=str(self._initial_cfg.timeout_seconds))

        # ---- Layout ----
        root = ttk.Frame(self, padding=(10, 10))
        root.grid(row=0, column=0, sticky="nsew")
        root.columnconfigure(0, weight=1)

        provider_frame = ttk.LabelFrame(root, text="Provider", padding=(8, 6))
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

        # Internal mapping: displayed name -> provider value.
        self._provider_name_to_value = {name: value for name, value in _PROVIDERS}
        # Initialize selection
        self._provider_cb.set(self._provider_display_name(self._initial_cfg.provider))

        api_frame = ttk.LabelFrame(root, text="API Key", padding=(8, 6))
        api_frame.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        api_frame.columnconfigure(1, weight=1)

        ttk.Label(api_frame, text="API Key:").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._api_entry = ttk.Entry(api_frame, textvariable=self._api_key_var, show="*")
        self._api_entry.grid(row=0, column=1, sticky="ew", pady=3)

        model_frame = ttk.LabelFrame(root, text="Model", padding=(8, 6))
        model_frame.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        model_frame.columnconfigure(1, weight=1)

        ttk.Label(model_frame, text="Model:").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=3
        )
        self._model_cb = ttk.Combobox(model_frame, textvariable=self._model_var)
        self._model_cb.grid(row=0, column=1, sticky="ew", pady=3)

        params = ttk.LabelFrame(root, text="Parameters", padding=(8, 6))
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

        # Status line
        self._status = ttk.Label(root, text="", foreground="gray")
        self._status.grid(row=4, column=0, sticky="w", pady=(8, 0))

        # Buttons
        btns = ttk.Frame(root)
        btns.grid(row=5, column=0, sticky="ew", pady=(10, 0))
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

        self._refresh_model_choices()

        # Modal behavior
        try:
            self.grab_set()
        except Exception:
            pass
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.after(0, self._api_entry.focus_set)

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
        else:
            # Reserved providers: allow free-form, but no official list yet.
            self._model_cb.configure(values=[])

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
            self._test_save_btn,
            self._reset_btn,
            self._cancel_btn,
        ):
            b.configure(state=state)
        self._status.configure(text=msg)

    # ---- Model building + validation ----
    def _build_config(self) -> tuple[LLMConfig | None, str | None]:
        provider = self._selected_provider()
        api_key = self._api_key_var.get().strip()
        model = self._model_var.get().strip()
        base_url = self._base_url_var.get().strip()

        # Validation
        if not api_key:
            return None, "API Key must not be empty."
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

    # ---- Actions ----
    def _on_cancel(self) -> None:
        self.destroy()

    def _on_reset(self) -> None:
        base = LLMConfig()
        self._provider_cb.set(self._provider_display_name(base.provider))
        self._provider_var.set(base.provider)
        self._api_key_var.set("")
        self._model_var.set(base.model)
        self._temp_var.set(float(base.temperature))
        self._max_tokens_var.set(str(base.max_tokens))
        self._base_url_var.set(base.base_url)
        self._timeout_var.set(str(base.timeout_seconds))
        self._refresh_model_choices()
        self._status.configure(text="Reset to defaults (not saved).")

    def _persist_and_close(self, cfg: LLMConfig) -> None:
        save_llm_config(cfg)
        if self._on_saved is not None:
            try:
                self._on_saved(cfg)
            except Exception:
                # Don't block closing due to callback issues.
                pass
        self.destroy()

    def _on_save(self) -> None:
        cfg, err = self._build_config()
        if err is not None or cfg is None:
            messagebox.showerror("Invalid config", err or "Invalid configuration.")
            return
        self._persist_and_close(cfg)

    def _on_test_save(self) -> None:
        cfg, err = self._build_config()
        if err is not None or cfg is None:
            messagebox.showerror("Invalid config", err or "Invalid configuration.")
            return

        if cfg.provider not in ("deepseek", "openai", "glm"):
            messagebox.showwarning(
                "Provider not supported",
                "Only DeepSeek/OpenAI are implemented. Please choose one of them to test.",
            )
            return

        self._set_busy(True, "Testing LLM connection...")

        def worker() -> None:
            ok = False
            msg = ""
            try:
                client = create_llm_client(cfg)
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
                    self._persist_and_close(cfg)

            try:
                self.after(0, on_done)
            except Exception:
                # Dialog already closed; ignore.
                pass

        t = threading.Thread(target=worker, name="LLMConfigTest", daemon=True)
        t.start()


__all__ = ["ConfigDialog"]
