"""llm_client.py (v0.2 T2)

Defines an LLM client abstraction and a DeepSeek API implementation.

Design intent:
- Keep UI/game-loop code independent from vendor-specific HTTP calls.
- Return a simple (action, reason) tuple that higher-level logic can consume.

Important:
- stdout is protocol-only; this module must not print to stdout.
- Use logging for diagnostics.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import json
import logging
import re
import time
from typing import Any, Callable

try:
    from openai import OpenAI
    from openai import (
        APIConnectionError,
        APITimeoutError,
        AuthenticationError,
        RateLimitError,
        APIStatusError,
    )
except Exception:  # pragma: no cover
    # Allow importing this module in environments where `openai` is not installed.
    # Important: do NOT alias these to `Exception`, otherwise our `except X:` blocks
    # will catch unrelated exceptions during unit tests.
    class _MissingOpenAISDKError(Exception):
        pass

    OpenAI = None  # type: ignore[assignment]
    APIConnectionError = _MissingOpenAISDKError  # type: ignore[assignment]
    APITimeoutError = _MissingOpenAISDKError  # type: ignore[assignment]
    AuthenticationError = _MissingOpenAISDKError  # type: ignore[assignment]
    RateLimitError = _MissingOpenAISDKError  # type: ignore[assignment]
    APIStatusError = _MissingOpenAISDKError  # type: ignore[assignment]

from config import LLMConfig, LLMProvider


logger = logging.getLogger(__name__)


class LLMClient(ABC):
    """Abstract interface for LLM suggestion generation."""

    @abstractmethod
    def generate_suggestion(
        self,
        prompt: str,
        *,
        stream_handler: Callable[[str, str], None] | None = None,
        raw_output_handler: Callable[[str], None] | None = None,
    ) -> tuple[str, str]:
        """Generate the next action suggestion.

        Returns:
            (action, reason)
        """


def _strip_code_fences(text: str) -> str:
    # Removes ```...``` fences if the model wraps JSON in a code block.
    return re.sub(
        r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip(), flags=re.IGNORECASE
    )


def strip_code_fences(text: str) -> str:
    """Public wrapper for code-fence stripping.

    v0.3 InstructionList parsing wants to reuse the same fence cleanup behavior.
    """
    return _strip_code_fences(text)


def _extract_first_json_object(text: str) -> dict[str, Any] | None:
    """Best-effort extraction of the first JSON object from a string."""

    cleaned = _strip_code_fences(text)
    # Fast path: whole string is JSON object.
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    # Heuristic: scan for a brace-balanced JSON object substring.
    #
    # Why not regex?
    # - Models often output: <analysis text> + { ...nested objects... }
    # - A non-greedy regex will stop at the first inner '}', returning an incomplete object
    #   (e.g., the first item inside action_list), causing confusing "missing fields" errors.
    def _scan_balanced_object(start: int) -> str | None:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(cleaned)):
            ch = cleaned[i]
            if in_str:
                if esc:
                    esc = False
                    continue
                if ch == "\\":
                    esc = True
                    continue
                if ch == '"':
                    in_str = False
                continue
            # not in string
            if ch == '"':
                in_str = True
                continue
            if ch == "{":
                depth += 1
                continue
            if ch == "}":
                depth -= 1
                if depth == 0:
                    return cleaned[start : i + 1]
                continue
        return None

    # Find each '{' and attempt to parse the first balanced object.
    for m in re.finditer(r"\{", cleaned):
        start = m.start()
        candidate = _scan_balanced_object(start)
        if not candidate:
            continue
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except Exception:
            continue
    return None


def extract_first_json_object(text: str) -> dict[str, Any] | None:
    """Public wrapper for first-JSON-object extraction.

    Used by v0.3 strict JSON parsing for `{"action_list": [...], "reason": "..."}`.
    """
    return _extract_first_json_object(text)


def _extract_last_balanced_json_object_text(text: str) -> str | None:
    """Return the last brace-balanced JSON object substring in text, if any.

    This helps separate "reasoning/thinking" prose from the final JSON output when
    providers put both into the same `content` field.
    """
    if not isinstance(text, str) or not text:
        return None
    s = _strip_code_fences(text)

    # Scan from left to right but keep the last successfully-parsed balanced object.
    # Heuristic:
    # - Prefer the outermost v0.3 structured output object that contains "action_list".
    #   (Otherwise we'd often end up returning the last inner action object.)
    # - Fallback to the last valid dict object.
    last_good_any: str | None = None
    last_good_action_list: str | None = None

    def _scan_balanced_object(start: int) -> str | None:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(s)):
            ch = s[i]
            if in_str:
                if esc:
                    esc = False
                    continue
                if ch == "\\":
                    esc = True
                    continue
                if ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
                continue
            if ch == "{":
                depth += 1
                continue
            if ch == "}":
                depth -= 1
                if depth == 0:
                    return s[start : i + 1]
                continue
        return None

    for m in re.finditer(r"\{", s):
        start = m.start()
        candidate = _scan_balanced_object(start)
        if not candidate:
            continue
        try:
            data = json.loads(candidate)
        except Exception:
            continue
        if isinstance(data, dict):
            last_good_any = candidate
            # v0.3 structured output shape
            if (
                "action_list" in data
                and "reason" in data
                and isinstance(data.get("action_list"), list)
            ):
                last_good_action_list = candidate

    return last_good_action_list or last_good_any


def _parse_action_reason(text: str) -> tuple[str, str]:
    """Parse a model response into (action, reason)."""

    cleaned = _strip_code_fences(text)

    # 1) JSON format: {"action": "...", "reason": "..."}
    # If the model includes thinking + final JSON in the same text, prefer the final JSON.
    last_obj_text = _extract_last_balanced_json_object_text(cleaned)
    if isinstance(last_obj_text, str) and last_obj_text.strip():
        cleaned = last_obj_text.strip()

    obj = _extract_first_json_object(cleaned)
    if obj is not None:
        # v0.3 structured output: {"action_list": [...], "reason": "..."}
        if (
            "action_list" in obj
            and isinstance(obj.get("action_list"), list)
            and isinstance(obj.get("reason"), str)
        ):
            # We don't return an executable command here; callers that need to execute
            # the list should parse the structured object themselves (see suggestion_generator.py).
            return "WAIT", str(obj.get("reason") or "").strip()

        action = obj.get("action") or obj.get("command")
        reason = obj.get("reason") or obj.get("rationale") or obj.get("explanation")
        if isinstance(action, str) and action.strip():
            return action.strip(), str(reason).strip() if reason is not None else ""

    # 2) Line format:
    # Action: ...
    # Reason: ...
    action_match = re.search(r"(?im)^\s*action\s*:\s*(.+?)\s*$", cleaned)
    reason_match = re.search(
        r"(?im)^\s*(reason|rationale|explanation)\s*:\s*(.+?)\s*$", cleaned
    )
    if action_match:
        action = action_match.group(1).strip()
        reason = reason_match.group(2).strip() if reason_match else ""
        return action, reason

    # 3) Fallback: no parseable action. Return WAIT with raw text as reason.
    return "WAIT", cleaned.strip()


def _log_parsed_model_output(parse_text: str) -> None:
    """Log a high-signal summary of the parsed model output.

    We support both:
    - Legacy v0.2 single-action outputs: {"action": "...", "reason": "..."}
    - v0.3 structured outputs: {"action_list": [...], "reason": "..."}
    """
    try:
        obj = _extract_first_json_object(parse_text)
    except Exception:
        obj = None

    if isinstance(obj, dict) and isinstance(obj.get("action_list"), list):
        action_list = obj.get("action_list")  # type: ignore[assignment]
        first_type = ""
        try:
            if action_list and isinstance(action_list[0], dict):
                t = action_list[0].get("type")
                first_type = str(t).strip().upper() if isinstance(t, str) else ""
        except Exception:
            first_type = ""
        logger.info(
            "LLM parsed structured output: action_list_len=%s first_action_type=%s",
            len(action_list),
            first_type or "<missing>",
        )
        return

    action, reason = _parse_action_reason(parse_text)
    logger.info("LLM parsed legacy suggestion: action=%s reason=%s", action, reason)


class DeepSeekClient(LLMClient):
    """DeepSeek API client using OpenAI SDK (OpenAI-compatible chat completions)."""

    def __init__(self, config: LLMConfig):
        if not isinstance(config, LLMConfig):
            raise TypeError("config must be an LLMConfig")
        self.config = config
        # Lazy-init: lets us return a friendly "missing API key" without requiring the SDK.
        self._client: Any | None = None

    def generate_suggestion(
        self,
        prompt: str,
        *,
        stream_handler: Callable[[str, str], None] | None = None,
        raw_output_handler: Callable[[str], None] | None = None,
        content_output_handler: Callable[[str], None] | None = None,
        reasoning_output_handler: Callable[[str], None] | None = None,
    ) -> tuple[str, str]:
        if not isinstance(prompt, str):
            raise TypeError("prompt must be a string")

        if not self.config.api_key:
            return (
                "WAIT",
                "LLM API key missing (set STS_LLM_API_KEY).",
            )
        if OpenAI is None:
            return (
                "WAIT",
                "openai SDK is not installed (run `pip install -r requirements.txt`).",
            )
        if self._client is None:
            self._client = _build_openai_sdk_client(self.config)

        use_stream = stream_handler is not None

        logger.info(
            "LLM request: provider=deepseek model=%s base_url=%s temperature=%s max_tokens=%s prompt_len=%d",
            self.config.model,
            self.config.base_url,
            self.config.temperature,
            self.config.max_tokens,
            len(prompt),
        )

        # Only Qwen needs enable_thinking. Do NOT send unknown fields to other providers.
        extra_body: dict[str, Any] | None = None
        if self.config.provider == "qwen":
            extra_body = {"enable_thinking": True}

        try:
            result = _chat_completions_create(
                self._client,
                model=self.config.model,
                prompt=prompt,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                stream=use_stream,
                extra_body=extra_body,
            )
        except APITimeoutError:
            logger.warning(
                "LLM request timed out (timeout=%ss)", self.config.timeout_seconds
            )
            return "WAIT", "LLM request timed out."
        except AuthenticationError as e:
            logger.warning("LLM authentication failed: %s", e)
            return "WAIT", f"LLM authentication failed. {e}".strip()
        except RateLimitError as e:
            logger.warning("LLM rate limited: %s", e)
            return "WAIT", f"LLM rate limited. {e}".strip()
        except APIConnectionError as e:
            logger.warning("LLM request failed: %s", e)
            return "WAIT", f"LLM request failed: {e}"
        except APIStatusError as e:
            status = getattr(e, "status_code", None)
            logger.warning("LLM error status=%s err=%s", status, e)
            if status in (401, 403):
                return "WAIT", f"LLM authentication failed (HTTP {status}). {e}".strip()
            if status == 429:
                return "WAIT", f"LLM rate limited (HTTP 429). {e}".strip()
            if isinstance(status, int):
                return "WAIT", f"LLM error (HTTP {status}). {e}".strip()
            return "WAIT", f"LLM error. {e}".strip()
        except Exception as e:
            logger.warning("LLM request failed: %s", e)
            return "WAIT", f"LLM request failed: {e}"

        # Success path (streaming): emit incremental deltas.
        if use_stream:
            reasoning_parts: list[str] = []
            content_parts: list[str] = []

            last_emit_ts = 0.0
            pending_reasoning: list[str] = []
            pending_content: list[str] = []

            def flush_pending() -> None:
                nonlocal last_emit_ts
                if stream_handler is None:
                    return
                if pending_reasoning:
                    try:
                        stream_handler("reasoning", "".join(pending_reasoning))
                    except Exception:
                        # Best-effort; don't fail suggestion generation due to UI callback errors.
                        pass
                    pending_reasoning.clear()
                if pending_content:
                    try:
                        stream_handler("content", "".join(pending_content))
                    except Exception:
                        pass
                    pending_content.clear()
                last_emit_ts = time.time()

            try:
                for chunk in result:
                    # OpenAI SDK stream chunks use: chunk.choices[0].delta.content
                    choices = getattr(chunk, "choices", None)
                    if not choices:
                        continue
                    c0 = choices[0]
                    delta = getattr(c0, "delta", None)
                    if delta is None:
                        continue

                    rc = getattr(delta, "reasoning_content", None)
                    if isinstance(rc, str) and rc:
                        reasoning_parts.append(rc)
                        pending_reasoning.append(rc)

                    cc = getattr(delta, "content", None)
                    if isinstance(cc, str) and cc:
                        content_parts.append(cc)
                        pending_content.append(cc)

                    # Throttle UI updates to avoid flooding Tk with tiny chunks.
                    now = time.time()
                    if (now - last_emit_ts) >= 0.05 or len(pending_content) + len(
                        pending_reasoning
                    ) >= 50:
                        flush_pending()
            except APITimeoutError:
                logger.warning(
                    "LLM streaming request timed out (timeout=%ss)",
                    self.config.timeout_seconds,
                )
                return "WAIT", "LLM request timed out."
            except Exception as e:
                logger.warning("LLM streaming request failed: %s", e)
                return "WAIT", f"LLM request failed: {e}"
            finally:
                flush_pending()

            reasoning_text = "".join(reasoning_parts).strip()
            content_text = "".join(content_parts).strip()
        else:
            # Success path (non-stream): parse choices[0].message content.
            choices = getattr(result, "choices", None)
            if not isinstance(choices, list) or not choices:
                return "WAIT", "LLM response missing choices."

            msg = getattr(choices[0], "message", None)
            if msg is None:
                return "WAIT", "LLM response missing message."

            content = getattr(msg, "content", None)
            reasoning = getattr(msg, "reasoning_content", None)
            reasoning_text = reasoning.strip() if isinstance(reasoning, str) else ""
            content_text = content.strip() if isinstance(content, str) else ""

        # For logging/debugging: keep the full raw output (reasoning + content).
        full_parts: list[str] = []
        if reasoning_text:
            full_parts.append(reasoning_text)
        if content_text:
            full_parts.append(content_text)
        full_text = "\n\n".join(full_parts).strip()

        # Allow callers to capture the full raw output (for trace/replay).
        if raw_output_handler is not None:
            try:
                raw_output_handler(full_text)
            except Exception:
                pass

        # Also allow callers to capture separated reasoning/content if available.
        if content_output_handler is not None:
            try:
                content_output_handler(content_text or "")
            except Exception:
                pass
        if reasoning_output_handler is not None:
            try:
                reasoning_output_handler(reasoning_text or "")
            except Exception:
                pass

        # For parsing/result: prefer content (reasoning is supplementary).
        # For parsing/result: prefer content (reasoning is supplementary).
        parse_text = content_text or full_text

        # Provider-agnostic "thinking vs final" separation:
        # If content contains prose + a final JSON object, parse only the final JSON.
        last_obj_text = _extract_last_balanced_json_object_text(parse_text)
        if isinstance(last_obj_text, str) and last_obj_text.strip():
            parse_text = last_obj_text.strip()

        if not parse_text:
            return "WAIT", "LLM response content is empty."

        # Log raw model output text (full).
        if full_text:
            logger.info("LLM raw output:\n%s", full_text)
        if reasoning_text:
            logger.info("LLM reasoning_content:\n%s", reasoning_text)
        if content_text:
            logger.info("LLM content:\n%s", content_text)

        # Log a summary that matches the active schema (legacy vs structured).
        _log_parsed_model_output(parse_text)
        action, reason = _parse_action_reason(parse_text)
        return action, reason


class OpenAIClient(LLMClient):
    """OpenAI API client using OpenAI SDK."""

    def __init__(self, config: LLMConfig):
        if not isinstance(config, LLMConfig):
            raise TypeError("config must be an LLMConfig")
        self.config = config
        self._client: Any | None = None

    def generate_suggestion(
        self,
        prompt: str,
        *,
        stream_handler: Callable[[str, str], None] | None = None,
        raw_output_handler: Callable[[str], None] | None = None,
        content_output_handler: Callable[[str], None] | None = None,
        reasoning_output_handler: Callable[[str], None] | None = None,
    ) -> tuple[str, str]:
        if not isinstance(prompt, str):
            raise TypeError("prompt must be a string")

        if not self.config.api_key:
            return (
                "WAIT",
                "LLM API key missing (set STS_LLM_API_KEY).",
            )
        if OpenAI is None:
            return (
                "WAIT",
                "openai SDK is not installed (run `pip install -r requirements.txt`).",
            )
        if self._client is None:
            self._client = _build_openai_sdk_client(self.config)

        use_stream = stream_handler is not None
        logger.info(
            "LLM request: provider=openai model=%s base_url=%s temperature=%s max_tokens=%s prompt_len=%d",
            self.config.model,
            self.config.base_url,
            self.config.temperature,
            self.config.max_tokens,
            len(prompt),
        )

        # Qwen (DashScope) supports OpenAI-compatible `extra_body={"enable_thinking": true}`.
        # Do NOT send it to OpenAI/GLM endpoints, they may reject unknown fields.
        extra_body: dict[str, Any] | None = None
        if self.config.provider == "qwen":
            extra_body = {"enable_thinking": True}

        try:
            result = _chat_completions_create(
                self._client,
                model=self.config.model,
                prompt=prompt,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                stream=use_stream,
                extra_body=extra_body,
            )
        except APITimeoutError:
            logger.warning(
                "LLM request timed out (timeout=%ss)", self.config.timeout_seconds
            )
            return "WAIT", "LLM request timed out."
        except AuthenticationError as e:
            logger.warning("LLM authentication failed: %s", e)
            return "WAIT", f"LLM authentication failed. {e}".strip()
        except RateLimitError as e:
            logger.warning("LLM rate limited: %s", e)
            return "WAIT", f"LLM rate limited. {e}".strip()
        except APIConnectionError as e:
            logger.warning("LLM request failed: %s", e)
            return "WAIT", f"LLM request failed: {e}"
        except APIStatusError as e:
            status = getattr(e, "status_code", None)
            logger.warning("LLM error status=%s err=%s", status, e)
            if status in (401, 403):
                return "WAIT", f"LLM authentication failed (HTTP {status}). {e}".strip()
            if status == 429:
                return "WAIT", f"LLM rate limited (HTTP 429). {e}".strip()
            if isinstance(status, int):
                return "WAIT", f"LLM error (HTTP {status}). {e}".strip()
            return "WAIT", f"LLM error. {e}".strip()
        except Exception as e:
            logger.warning("LLM request failed: %s", e)
            return "WAIT", f"LLM request failed: {e}"

        if use_stream:
            # Reuse DeepSeek streaming aggregator behavior.
            reasoning_parts: list[str] = []
            content_parts: list[str] = []
            last_emit_ts = 0.0
            pending_reasoning: list[str] = []
            pending_content: list[str] = []

            def flush_pending() -> None:
                nonlocal last_emit_ts
                if stream_handler is None:
                    return
                if pending_reasoning:
                    try:
                        stream_handler("reasoning", "".join(pending_reasoning))
                    except Exception:
                        pass
                    pending_reasoning.clear()
                if pending_content:
                    try:
                        stream_handler("content", "".join(pending_content))
                    except Exception:
                        pass
                    pending_content.clear()
                last_emit_ts = time.time()

            try:
                for chunk in result:
                    choices = getattr(chunk, "choices", None)
                    if not choices:
                        continue
                    c0 = choices[0]
                    delta = getattr(c0, "delta", None)
                    if delta is None:
                        continue

                    # OpenAI does not standardize reasoning_content, but keep compatibility if present.
                    rc = getattr(delta, "reasoning_content", None)
                    if isinstance(rc, str) and rc:
                        reasoning_parts.append(rc)
                        pending_reasoning.append(rc)

                    cc = getattr(delta, "content", None)
                    if isinstance(cc, str) and cc:
                        content_parts.append(cc)
                        pending_content.append(cc)

                    now = time.time()
                    if (now - last_emit_ts) >= 0.05 or len(pending_content) + len(
                        pending_reasoning
                    ) >= 50:
                        flush_pending()
            except Exception as e:
                logger.warning("LLM streaming request failed: %s", e)
                return "WAIT", f"LLM request failed: {e}"
            finally:
                flush_pending()

            reasoning_text = "".join(reasoning_parts).strip()
            content_text = "".join(content_parts).strip()
        else:
            choices = getattr(result, "choices", None)
            if not isinstance(choices, list) or not choices:
                return "WAIT", "LLM response missing choices."
            msg = getattr(choices[0], "message", None)
            if msg is None:
                return "WAIT", "LLM response missing message."
            content = getattr(msg, "content", None)
            reasoning = getattr(msg, "reasoning_content", None)
            reasoning_text = reasoning.strip() if isinstance(reasoning, str) else ""
            content_text = content.strip() if isinstance(content, str) else ""

        full_parts: list[str] = []
        if reasoning_text:
            full_parts.append(reasoning_text)
        if content_text:
            full_parts.append(content_text)
        full_text = "\n\n".join(full_parts).strip()

        if raw_output_handler is not None:
            try:
                raw_output_handler(full_text)
            except Exception:
                pass

        if content_output_handler is not None:
            try:
                content_output_handler(content_text or "")
            except Exception:
                pass
        if reasoning_output_handler is not None:
            try:
                reasoning_output_handler(reasoning_text or "")
            except Exception:
                pass

        parse_text = content_text or full_text
        if not parse_text:
            return "WAIT", "LLM response content is empty."

        if full_text:
            logger.info("LLM raw output:\n%s", full_text)
        if reasoning_text:
            logger.info("LLM reasoning_content:\n%s", reasoning_text)
        if content_text:
            logger.info("LLM content:\n%s", content_text)

        _log_parsed_model_output(parse_text)
        action, reason = _parse_action_reason(parse_text)
        return action, reason


class AnthropicClient(LLMClient):
    """Placeholder for v0.2 (not implemented)."""

    def __init__(self, config: LLMConfig):
        self.config = config

    def generate_suggestion(
        self,
        prompt: str,
        *,
        stream_handler: Callable[[str, str], None] | None = None,
        raw_output_handler: Callable[[str], None] | None = None,
    ) -> tuple[str, str]:
        raise NotImplementedError("AnthropicClient is not implemented in v0.2")


def create_llm_client(config: LLMConfig) -> LLMClient:
    """Factory function to create an LLM client based on configuration."""

    if not isinstance(config, LLMConfig):
        raise TypeError("config must be an LLMConfig")

    provider: LLMProvider = config.provider
    if provider == "deepseek":
        return DeepSeekClient(config)
    if provider == "openai":
        return OpenAIClient(config)
    if provider == "glm":
        return OpenAIClient(config)
    if provider == "qwen":
        return OpenAIClient(config)
    # Defensive fallback (should be impossible due to Literal typing).
    raise ValueError(f"Unsupported provider: {provider!r}")


__all__ = [
    "LLMClient",
    "DeepSeekClient",
    "OpenAIClient",
    "create_llm_client",
    "strip_code_fences",
    "extract_first_json_object",
]


def _build_openai_sdk_client(config: LLMConfig) -> Any:
    """Build an OpenAI SDK client using config fields.

    Notes:
    - `base_url` allows OpenAI-compatible endpoints (e.g. DeepSeek).
    - We keep this as a function to make unit testing easy (monkeypatch OpenAI).
    """
    if OpenAI is None:  # pragma: no cover
        raise RuntimeError(
            "openai SDK is not installed. Run `pip install -r requirements.txt`."
        )
    base_url = (config.base_url or "").rstrip("/")
    return OpenAI(
        api_key=config.api_key, base_url=base_url, timeout=config.timeout_seconds
    )


def _chat_completions_create(
    client: Any,
    *,
    model: str,
    prompt: str,
    temperature: float,
    max_tokens: int,
    stream: bool,
    extra_body: dict[str, Any] | None = None,
) -> Any:
    """Wrapper for OpenAI SDK chat.completions.create."""
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": stream,
    }
    if isinstance(extra_body, dict) and extra_body:
        # OpenAI Python SDK supports `extra_body` for OpenAI-compatible endpoints.
        # IMPORTANT: only pass this when needed (some providers reject unknown fields).
        kwargs["extra_body"] = extra_body
    return client.chat.completions.create(**kwargs)
