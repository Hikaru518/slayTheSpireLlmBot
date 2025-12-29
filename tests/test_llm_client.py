"""
Test llm_client module functionality (v0.2 T2)

Test coverage:
1. create_llm_client() factory returns DeepSeekClient for deepseek provider
2. DeepSeekClient parses JSON content into (action, reason)
3. DeepSeekClient parses "Action: ... / Reason: ..." format
4. DeepSeekClient handles missing API key gracefully (no network call)
5. DeepSeekClient handles request timeout (SDK timeout)
6. DeepSeekClient handles auth/rate/status errors and returns WAIT + readable reason

Notes:
- These tests do NOT hit the real network. They monkeypatch the OpenAI SDK client.
- DeepSeek chat completion API reference:
  https://api-docs.deepseek.com/zh-cn/api/create-chat-completion
- DeepSeek error codes reference:
  https://api-docs.deepseek.com/zh-cn/quick_start/error_codes
"""

from __future__ import annotations

from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any, Callable, Iterable, TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from _pytest.monkeypatch import MonkeyPatch

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import LLMConfig
from llm_client import DeepSeekClient, create_llm_client


def _install_fake_openai(
    monkeypatch: "MonkeyPatch",
    *,
    create_impl: Callable[..., Any],
) -> None:
    """Monkeypatch llm_client.OpenAI so unit tests never call the real SDK/network."""

    class _FakeCompletions:
        def create(self, **kwargs: Any) -> Any:
            return create_impl(**kwargs)

    class _FakeChat:
        def __init__(self) -> None:
            self.completions = _FakeCompletions()

    class _FakeOpenAI:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.chat = _FakeChat()

    monkeypatch.setattr("llm_client.OpenAI", _FakeOpenAI)


def _completion_with_content(text: str) -> Any:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(message=SimpleNamespace(content=text)),
        ]
    )


def _stream_chunks(chunks: list[Any]) -> Iterable[Any]:
    for c in chunks:
        yield c


class TestLLMFactory:
    def test_factory_returns_deepseek_client(self) -> None:
        """Test 1: Factory returns DeepSeekClient when provider=deepseek."""
        cfg = LLMConfig(provider="deepseek", api_key="k")
        client = create_llm_client(cfg)
        assert isinstance(client, DeepSeekClient)


class TestDeepSeekClient:
    def test_missing_api_key_returns_wait(self) -> None:
        """Test 2: Missing API key returns (WAIT, message) without making an HTTP request."""
        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key=None))
        action, reason = client.generate_suggestion("hi")
        assert action == "WAIT"
        assert "API key" in reason

    def test_success_parses_json_action_reason(
        self, monkeypatch: "MonkeyPatch"
    ) -> None:
        """Test 3: Successful 200 response parses JSON string content into (action, reason)."""

        def fake_create(**kwargs: Any) -> Any:
            return _completion_with_content(
                '{"action":"PLAY 0","reason":"Play the leftmost card."}'
            )

        _install_fake_openai(monkeypatch, create_impl=fake_create)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt")
        assert action == "PLAY 0"
        assert "leftmost" in reason

    def test_success_parses_action_reason_lines(
        self, monkeypatch: "MonkeyPatch"
    ) -> None:
        """Test 4: Successful 200 response parses Action/Reason line format."""

        def fake_create(**kwargs: Any) -> Any:
            return _completion_with_content("Action: END\nReason: No good plays remain.")

        _install_fake_openai(monkeypatch, create_impl=fake_create)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt")
        assert action == "END"
        assert "No good plays" in reason

    def test_reasoning_content_not_in_returned_reason(
        self, monkeypatch: "MonkeyPatch"
    ) -> None:
        """Test: reasoning_content is not included in the returned (action, reason) for GUI display."""

        def fake_create(**kwargs: Any) -> Any:
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            reasoning_content="THOUGHTS: this is long chain-of-thought...",
                            content='{"action":"WAIT","reason":"Keep going."}',
                        )
                    )
                ]
            )

        _install_fake_openai(monkeypatch, create_impl=fake_create)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt")
        assert action == "WAIT"
        assert reason == "Keep going."
        assert "THOUGHTS" not in reason

    def test_streaming_emits_reasoning_and_content(
        self, monkeypatch: "MonkeyPatch"
    ) -> None:
        """Streaming mode: emits deltas and still returns the parsed (action, reason)."""

        events: list[tuple[str, str]] = []

        def handler(kind: str, text: str) -> None:
            events.append((kind, text))

        chunks = [
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(reasoning_content="I should play safe. ")
                    )
                ]
            ),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        delta=SimpleNamespace(
                            content='{"action":"WAIT","reason":"Keep going."}'
                        )
                    )
                ]
            ),
        ]

        def fake_create(**kwargs: Any) -> Any:
            assert kwargs.get("stream") is True
            return _stream_chunks(chunks)

        _install_fake_openai(monkeypatch, create_impl=fake_create)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt", stream_handler=handler)
        assert action == "WAIT"
        assert reason == "Keep going."
        assert any(k == "reasoning" and "play safe" in t for k, t in events)
        assert any(k == "content" and "Keep going" in t for k, t in events)

    def test_action_list_json_does_not_get_truncated_to_inner_action(
        self, monkeypatch: "MonkeyPatch"
    ) -> None:
        """Regression: v0.3 action_list JSON should not be reduced to the last inner action object."""

        # This simulates a provider returning the final JSON with nested action objects.
        # The legacy parser should NOT end up with reason being just the last inner {"type":"PLAY",...}.
        content = (
            "{\n"
            '  "action_list": [\n'
            '    {"type":"POTION","mode":"use","slot":0},\n'
            '    {"type":"PLAY","card_uuid":"u1"},\n'
            '    {"type":"PLAY","card_uuid":"u2"}\n'
            "  ],\n"
            '  "reason": "do potion then play"\n'
            "}\n"
        )

        def fake_create(**kwargs: Any) -> Any:
            return _completion_with_content(content)

        _install_fake_openai(monkeypatch, create_impl=fake_create)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt")
        assert action == "WAIT"
        assert reason == "do potion then play"

    def test_timeout_returns_wait(self, monkeypatch: "MonkeyPatch") -> None:
        """Test 5: SDK timeout returns WAIT with a readable reason."""

        class FakeTimeoutError(Exception):
            pass

        monkeypatch.setattr("llm_client.APITimeoutError", FakeTimeoutError)

        def fake_create(**kwargs: Any) -> Any:
            raise FakeTimeoutError()

        _install_fake_openai(monkeypatch, create_impl=fake_create)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt")
        assert action == "WAIT"
        assert "timed out" in reason.lower()

    @pytest.mark.parametrize(
        "status_code,expected",
        [
            (401, "authentication failed"),
            (429, "rate limited"),
            (500, "LLM error"),
        ],
    )
    def test_http_errors_return_wait(
        self, monkeypatch: "MonkeyPatch", status_code: int, expected: str
    ) -> None:
        """Test 6: SDK errors map to WAIT and include a helpful error string."""

        class FakeAuthError(Exception):
            pass

        class FakeRateLimitError(Exception):
            pass

        class FakeStatusError(Exception):
            def __init__(self, status_code: int):
                super().__init__("oops")
                self.status_code = status_code

        monkeypatch.setattr("llm_client.AuthenticationError", FakeAuthError)
        monkeypatch.setattr("llm_client.RateLimitError", FakeRateLimitError)
        monkeypatch.setattr("llm_client.APIStatusError", FakeStatusError)

        def fake_create(**kwargs: Any) -> Any:
            if status_code == 401:
                raise FakeAuthError("oops")
            if status_code == 429:
                raise FakeRateLimitError("oops")
            raise FakeStatusError(status_code)

        _install_fake_openai(monkeypatch, create_impl=fake_create)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt")
        assert action == "WAIT"
        assert expected.lower() in reason.lower()
