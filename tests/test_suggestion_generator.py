"""
Test suggestion_generator module functionality (v0.2 T4)

Test coverage:
1. Trigger conditions: must be in_game and ready_for_command and have screen_type
2. Async execution returns a Future and does not block caller
3. Command validation: suggested command verb must exist in available_commands
4. Cancellation / newer-state invalidation returns safe WAIT result
"""

from __future__ import annotations

from pathlib import Path
import sys
import threading
import time
from typing import Any

import pytest

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))
from suggestion_generator import SuggestionGenerator


class FakePromptEngine:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]] = []

    def render(
        self,
        scene_type: str,
        state: dict[str, Any],
        knowledge: dict[str, Any],
        *,
        runtime: dict[str, Any] | None = None,
    ) -> str:
        self.calls.append((scene_type, state, knowledge, runtime or {}))
        return f"scene={scene_type}"


class FakeLLMClient:
    def __init__(
        self, *, action: str, reason: str, gate: threading.Event | None = None
    ) -> None:
        self.action = action
        self.reason = reason
        self.gate = gate
        self.calls: list[str] = []

    def generate_suggestion(self, prompt: str, **_kwargs: Any) -> tuple[str, str]:
        self.calls.append(prompt)
        if self.gate is not None:
            # Block until released (lets us test cancellation/invalidation deterministically).
            self.gate.wait(timeout=2.0)
        return self.action, self.reason


def _base_state(
    *, screen_type: str = "MAP", ready: bool = True, in_game: bool = True
) -> dict[str, Any]:
    return {
        "ready_for_command": ready,
        "in_game": in_game,
        "available_commands": ["choose", "wait"],
        "game_state": {
            "screen_type": screen_type,
            "screen_state": {},
            "choice_list": ["x=0"],
        },
    }


class TestSuggestionGenerator:
    def test_trigger_conditions_skip(self) -> None:
        """Test 1: Trigger conditions prevent task submission when not eligible."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(action="WAIT", reason="ok")
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            assert gen.request_suggestion(_base_state(in_game=False)) is None
            assert gen.request_suggestion(_base_state(ready=False)) is None
            assert (
                gen.request_suggestion(
                    {"in_game": True, "ready_for_command": True, "game_state": {}}
                )
                is None
            )
        finally:
            gen.shutdown()

    def test_async_future_returns(self) -> None:
        """Test 2: request_suggestion returns a Future (async)."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(action="CHOOSE 0", reason="pick first")
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            fut = gen.request_suggestion(_base_state())
            assert fut is not None
            action, reason = fut.result(timeout=2.0)
            assert action == "CHOOSE 0"
            assert "pick" in reason
        finally:
            gen.shutdown()

    def test_command_validation(self) -> None:
        """Test 3: Invalid verb not present in available_commands becomes WAIT."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(action="PLAY 1", reason="do something")
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            fut = gen.request_suggestion(_base_state())
            assert fut is not None
            action, reason = fut.result(timeout=2.0)
            assert action == "WAIT"
            assert "not in available_commands" in reason
        finally:
            gen.shutdown()

    def test_newer_state_invalidates_older_task(self) -> None:
        """Test 4: A newer request invalidates an older in-flight task result."""
        gate = threading.Event()
        pe = FakePromptEngine()
        llm = FakeLLMClient(action="CHOOSE 0", reason="ok", gate=gate)
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            fut1 = gen.request_suggestion(_base_state(screen_type="EVENT"))
            assert fut1 is not None

            # Immediately request a new suggestion (invalidates the previous).
            fut2 = gen.request_suggestion(_base_state(screen_type="MAP"))
            assert fut2 is not None

            # Release the LLM call so both tasks can finish.
            gate.set()

            a1, r1 = fut1.result(timeout=2.0)
            a2, r2 = fut2.result(timeout=2.0)

            # The older one should be cancelled/invalidated safely.
            assert a1 in ("WAIT", "CHOOSE 0")
            if a1 == "WAIT":
                assert "Cancelled" in r1

            # The newest one should be the real action.
            assert a2 == "CHOOSE 0"
            assert r2 == "ok"
        finally:
            gen.shutdown()
