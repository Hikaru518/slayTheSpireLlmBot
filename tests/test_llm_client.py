"""
Test llm_client module functionality (v0.2 T2)

Test coverage:
1. create_llm_client() factory returns DeepSeekClient for deepseek provider
2. DeepSeekClient parses JSON content into (action, reason)
3. DeepSeekClient parses "Action: ... / Reason: ..." format
4. DeepSeekClient handles missing API key gracefully (no network call)
5. DeepSeekClient handles request timeout (requests.exceptions.Timeout)
6. DeepSeekClient handles HTTP error statuses (401, 429, 500) and returns WAIT + readable reason

Notes:
- These tests do NOT hit the real DeepSeek network. They monkeypatch `requests.post`.
- DeepSeek chat completion API reference:
  https://api-docs.deepseek.com/zh-cn/api/create-chat-completion
- DeepSeek error codes reference:
  https://api-docs.deepseek.com/zh-cn/quick_start/error_codes
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any, TYPE_CHECKING

import pytest
import requests

if TYPE_CHECKING:
    from _pytest.monkeypatch import MonkeyPatch

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import LLMConfig
from llm_client import DeepSeekClient, create_llm_client


class FakeResponse:
    """Minimal fake response object to mimic `requests.Response` behavior used by our client."""

    def __init__(self, *, status_code: int, json_data: Any = None, text: str = ""):
        self.status_code = status_code
        self._json_data = json_data
        self.text = text

    def json(self) -> Any:
        if isinstance(self._json_data, Exception):
            raise self._json_data
        return self._json_data


class FakeStreamResponse:
    """Minimal streaming fake response (SSE via iter_lines)."""

    def __init__(self, *, status_code: int, lines: list[str]):
        self.status_code = status_code
        self._lines = lines
        self.text = ""

    def iter_lines(self, decode_unicode: bool = False) -> Any:
        # Our client uses decode_unicode=True.
        for line in self._lines:
            yield line if decode_unicode else line.encode("utf-8")

    def json(self) -> Any:
        raise ValueError("streaming response has no JSON body")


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

        def fake_post(*args: Any, **kwargs: Any) -> FakeResponse:
            # Simulate OpenAI-compatible response shape: choices[0].message.content
            return FakeResponse(
                status_code=200,
                json_data={
                    "choices": [
                        {
                            "message": {
                                "content": '{"action":"PLAY 0","reason":"Play the leftmost card."}'
                            }
                        }
                    ]
                },
            )

        # Monkeypatch requests.post so we never hit the real network.
        monkeypatch.setattr("llm_client.requests.post", fake_post)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt")
        assert action == "PLAY 0"
        assert "leftmost" in reason

    def test_success_parses_action_reason_lines(
        self, monkeypatch: "MonkeyPatch"
    ) -> None:
        """Test 4: Successful 200 response parses Action/Reason line format."""

        def fake_post(*args: Any, **kwargs: Any) -> FakeResponse:
            return FakeResponse(
                status_code=200,
                json_data={
                    "choices": [
                        {
                            "message": {
                                "content": "Action: END\nReason: No good plays remain."
                            }
                        }
                    ]
                },
            )

        monkeypatch.setattr("llm_client.requests.post", fake_post)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt")
        assert action == "END"
        assert "No good plays" in reason

    def test_reasoning_content_not_in_returned_reason(
        self, monkeypatch: "MonkeyPatch"
    ) -> None:
        """Test: reasoning_content is not included in the returned (action, reason) for GUI display."""

        def fake_post(*args: Any, **kwargs: Any) -> FakeResponse:
            return FakeResponse(
                status_code=200,
                json_data={
                    "choices": [
                        {
                            "message": {
                                "reasoning_content": "THOUGHTS: this is long chain-of-thought...",
                                "content": '{"action":"WAIT","reason":"Keep going."}',
                            }
                        }
                    ]
                },
            )

        monkeypatch.setattr("llm_client.requests.post", fake_post)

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

        sse_lines = [
            'data: {"choices":[{"delta":{"reasoning_content":"I should play safe. "}}]}',
            'data: {"choices":[{"delta":{"content":"{\\"action\\":\\"WAIT\\",\\"reason\\":\\"Keep going.\\"}"}}]}',
            "data: [DONE]",
        ]

        def fake_post(*args: Any, **kwargs: Any) -> FakeStreamResponse:
            assert kwargs.get("stream") is True
            return FakeStreamResponse(status_code=200, lines=sse_lines)

        monkeypatch.setattr("llm_client.requests.post", fake_post)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt", stream_handler=handler)
        assert action == "WAIT"
        assert reason == "Keep going."
        assert any(k == "reasoning" and "play safe" in t for k, t in events)
        assert any(k == "content" and "Keep going" in t for k, t in events)

    def test_timeout_returns_wait(self, monkeypatch: "MonkeyPatch") -> None:
        """Test 5: requests timeout returns WAIT with a readable reason."""

        def fake_post(*args: Any, **kwargs: Any) -> Any:
            raise requests.exceptions.Timeout()

        monkeypatch.setattr("llm_client.requests.post", fake_post)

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
        """Test 6: Non-200 responses map to WAIT and include a helpful error string."""

        def fake_post(*args: Any, **kwargs: Any) -> FakeResponse:
            # Simulate DeepSeek error shape: {"error": {"message": "..."}}
            return FakeResponse(
                status_code=status_code,
                json_data={"error": {"message": "oops"}},
                text="oops",
            )

        monkeypatch.setattr("llm_client.requests.post", fake_post)

        client = DeepSeekClient(LLMConfig(provider="deepseek", api_key="k"))
        action, reason = client.generate_suggestion("prompt")
        assert action == "WAIT"
        assert expected.lower() in reason.lower()
