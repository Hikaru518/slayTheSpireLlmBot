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

import requests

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

    # Heuristic: find the first {...} block and try to parse.
    # Non-greedy so we can iterate and find a valid one.
    for m in re.finditer(r"\{[\s\S]*?\}", cleaned):
        candidate = m.group(0)
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except Exception:
            continue
    return None


def _parse_action_reason(text: str) -> tuple[str, str]:
    """Parse a model response into (action, reason)."""

    cleaned = _strip_code_fences(text)

    # 1) JSON format: {"action": "...", "reason": "..."}
    obj = _extract_first_json_object(cleaned)
    if obj is not None:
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


class DeepSeekClient(LLMClient):
    """DeepSeek API client (OpenAI-compatible chat completions)."""

    def __init__(self, config: LLMConfig):
        if not isinstance(config, LLMConfig):
            raise TypeError("config must be an LLMConfig")
        self.config = config

    def _endpoint(self) -> str:
        base = (self.config.base_url or "").rstrip("/")
        return f"{base}/chat/completions"

    def generate_suggestion(
        self,
        prompt: str,
        *,
        stream_handler: Callable[[str, str], None] | None = None,
    ) -> tuple[str, str]:
        if not isinstance(prompt, str):
            raise TypeError("prompt must be a string")

        if not self.config.api_key:
            return (
                "WAIT",
                "LLM API key missing (set STS_LLM_API_KEY or DEEPSEEK_API_KEY).",
            )

        url = self._endpoint()
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        use_stream = stream_handler is not None
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }
        if use_stream:
            payload["stream"] = True

        logger.info(
            "LLM request: provider=deepseek model=%s url=%s temperature=%s max_tokens=%s prompt_len=%d",
            self.config.model,
            url,
            self.config.temperature,
            self.config.max_tokens,
            len(prompt),
        )

        try:
            resp = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=self.config.timeout_seconds,
                stream=use_stream,
            )
        except requests.exceptions.Timeout:
            logger.warning(
                "LLM request timed out (timeout=%ss)", self.config.timeout_seconds
            )
            return "WAIT", "LLM request timed out."
        except requests.exceptions.RequestException as e:
            logger.warning("LLM request failed: %s", e)
            return "WAIT", f"LLM request failed: {e}"

        if resp.status_code != 200:
            logger.warning("LLM response error: http_status=%s", resp.status_code)
            # Extract a useful error message.
            error_msg = ""
            data: Any = None
            try:
                data = resp.json()
            except Exception:
                data = None
            if isinstance(data, dict):
                err = data.get("error")
                if isinstance(err, dict):
                    error_msg = str(err.get("message") or err.get("type") or err)
                elif err is not None:
                    error_msg = str(err)
            if not error_msg:
                # Fallback to response text.
                try:
                    error_msg = (resp.text or "").strip()
                except Exception:
                    error_msg = ""

            if error_msg:
                logger.warning("LLM error body: %s", error_msg)

            status = resp.status_code
            if status in (401, 403):
                return (
                    "WAIT",
                    f"LLM authentication failed (HTTP {status}). {error_msg}".strip(),
                )
            if status == 429:
                return "WAIT", f"LLM rate limited (HTTP 429). {error_msg}".strip()
            return "WAIT", f"LLM error (HTTP {status}). {error_msg}".strip()

        # Success path (streaming): parse SSE chunks and emit incremental deltas.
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
                for raw in resp.iter_lines(decode_unicode=True):
                    if not raw:
                        continue
                    line = raw.strip()
                    # SSE comments / heartbeats start with ":".
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue

                    data_str = line[len("data:") :].strip()
                    if data_str == "[DONE]":
                        break

                    try:
                        chunk = json.loads(data_str)
                    except Exception:
                        continue
                    if not isinstance(chunk, dict):
                        continue

                    choices = chunk.get("choices")
                    if not isinstance(choices, list) or not choices:
                        continue
                    c0 = choices[0] if isinstance(choices[0], dict) else {}
                    delta = c0.get("delta") if isinstance(c0, dict) else None
                    if not isinstance(delta, dict):
                        continue

                    rc = delta.get("reasoning_content")
                    if isinstance(rc, str) and rc:
                        reasoning_parts.append(rc)
                        pending_reasoning.append(rc)

                    cc = delta.get("content")
                    if isinstance(cc, str) and cc:
                        content_parts.append(cc)
                        pending_content.append(cc)

                    # Throttle UI updates to avoid flooding Tk with tiny chunks.
                    now = time.time()
                    if (now - last_emit_ts) >= 0.05 or len(pending_content) + len(
                        pending_reasoning
                    ) >= 50:
                        flush_pending()
            except requests.exceptions.Timeout:
                logger.warning(
                    "LLM streaming request timed out (timeout=%ss)",
                    self.config.timeout_seconds,
                )
                return "WAIT", "LLM request timed out."
            except requests.exceptions.RequestException as e:
                logger.warning("LLM streaming request failed: %s", e)
                return "WAIT", f"LLM request failed: {e}"
            finally:
                flush_pending()

            reasoning_text = "".join(reasoning_parts).strip()
            content_text = "".join(content_parts).strip()
        else:
            # Success path (non-stream): parse choices[0].message content.
            data: Any = None
            try:
                data = resp.json()
            except Exception:
                data = None

            if not isinstance(data, dict):
                return "WAIT", "LLM response JSON is not an object."

            choices = data.get("choices")
            if not isinstance(choices, list) or not choices:
                return "WAIT", "LLM response missing choices."

            msg = choices[0].get("message") if isinstance(choices[0], dict) else None
            if not isinstance(msg, dict):
                return "WAIT", "LLM response missing message."

            content = msg.get("content")
            reasoning = msg.get("reasoning_content")
            reasoning_text = reasoning.strip() if isinstance(reasoning, str) else ""
            content_text = content.strip() if isinstance(content, str) else ""

        # For logging/debugging: keep the full raw output (reasoning + content).
        full_parts: list[str] = []
        if reasoning_text:
            full_parts.append(reasoning_text)
        if content_text:
            full_parts.append(content_text)
        full_text = "\n\n".join(full_parts).strip()

        # For parsing/result: prefer content (reasoning is supplementary).
        parse_text = content_text or full_text

        if not parse_text:
            return "WAIT", "LLM response content is empty."

        # Log raw model output text (full).
        if full_text:
            logger.info("LLM raw output:\n%s", full_text)
        if reasoning_text:
            logger.info("LLM reasoning_content:\n%s", reasoning_text)
        if content_text:
            logger.info("LLM content:\n%s", content_text)

        action, reason = _parse_action_reason(parse_text)
        logger.info(
            "LLM parsed suggestion: action=%s reason=%s",
            action,
            reason,
        )
        return action, reason


class OpenAIClient(LLMClient):
    """Placeholder for v0.2 (not implemented)."""

    def __init__(self, config: LLMConfig):
        self.config = config

    def generate_suggestion(
        self,
        prompt: str,
        *,
        stream_handler: Callable[[str, str], None] | None = None,
    ) -> tuple[str, str]:
        raise NotImplementedError("OpenAIClient is not implemented in v0.2")


class AnthropicClient(LLMClient):
    """Placeholder for v0.2 (not implemented)."""

    def __init__(self, config: LLMConfig):
        self.config = config

    def generate_suggestion(
        self,
        prompt: str,
        *,
        stream_handler: Callable[[str, str], None] | None = None,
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
    if provider == "anthropic":
        return AnthropicClient(config)
    # Defensive fallback (should be impossible due to Literal typing).
    raise ValueError(f"Unsupported provider: {provider!r}")


__all__ = [
    "LLMClient",
    "DeepSeekClient",
    "OpenAIClient",
    "AnthropicClient",
    "create_llm_client",
]
