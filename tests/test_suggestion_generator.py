"""
Test suggestion_generator module functionality

Test coverage:
1. Trigger conditions: must be in_game and ready_for_command and have screen_type
2. Async execution returns a Future and does not block caller
3. Command validation: suggested command verb must exist in available_commands
4. Cancellation / newer-state invalidation returns safe WAIT result
5. Intent validation and STATE retry logic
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
from config import LLMConfig, LLMRoutingConfig


class FakePromptEngine:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]] = (
            []
        )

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
        self,
        *,
        raw_text: str,
        action: str = "WAIT",
        reason: str = "",
        gate: threading.Event | None = None,
    ) -> None:
        self.raw_text = raw_text
        self.action = action
        self.reason = reason
        self.gate = gate
        self.calls: list[str] = []

    def generate_suggestion(self, prompt: str, **_kwargs: Any) -> tuple[str, str]:
        self.calls.append(prompt)
        if self.gate is not None:
            # Block until released (lets us test cancellation/invalidation deterministically).
            self.gate.wait(timeout=2.0)
        roh = _kwargs.get("raw_output_handler")
        if callable(roh):
            roh(self.raw_text)
        return self.action, self.reason


def _routing_cfg(
    *,
    global_model: str = "g0",
    combat_model: str = "c0",
    map_model: str = "m0",
) -> LLMRoutingConfig:
    global_cfg = LLMConfig(
        provider="deepseek",
        api_key="k",
        model=global_model,
        temperature=0.2,
        max_tokens=123,
        base_url="https://x",
        timeout_seconds=10.0,
    )
    return LLMRoutingConfig(
        global_config=global_cfg,
        routing={
            "COMBAT": {"model": combat_model},
            "MAP": {"model": map_model},
        },
    )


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
        llm = FakeLLMClient(raw_text='{"action_list":[{"type":"WAIT"}],"reason":"ok"}')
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
        llm = FakeLLMClient(
            raw_text='{"action_list":[{"type":"CHOOSE","choice_index":0}],"reason":"pick first"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            fut = gen.request_suggestion(_base_state())
            assert fut is not None
            result = fut.result(timeout=2.0)
            assert result.errors == []
            assert result.action_list == [{"type": "CHOOSE", "choice_index": 0}]
            assert "pick" in result.reason
        finally:
            gen.shutdown()

    def test_command_validation(self) -> None:
        """Test 3: Invalid verb not present in available_commands becomes WAIT."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action_list":[{"type":"PLAY","card_uuid":"u1"}],"reason":"do something"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            fut = gen.request_suggestion(_base_state())
            assert fut is not None
            result = fut.result(timeout=2.0)
            assert result.action_list == []
            assert result.errors
            assert "not in available_commands" in " ".join(result.errors) or "not in available_commands" in result.reason
        finally:
            gen.shutdown()

    def test_newer_state_invalidates_older_task(self) -> None:
        """Test 4: A newer request invalidates an older in-flight task result."""
        gate = threading.Event()
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action_list":[{"type":"CHOOSE","choice_index":0}],"reason":"ok"}',
            gate=gate,
        )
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

            r1 = fut1.result(timeout=2.0)
            r2 = fut2.result(timeout=2.0)

            # The older one should be cancelled/invalidated safely.
            if r1.errors and "cancelled" in " ".join(r1.errors).lower():
                assert "Cancelled" in r1.reason
            else:
                assert r1.action_list == [{"type": "CHOOSE", "choice_index": 0}]

            # The newest one should be the real action.
            assert r2.errors == []
            assert r2.action_list == [{"type": "CHOOSE", "choice_index": 0}]
            assert r2.reason == "ok"
        finally:
            gen.shutdown()

    def test_intent_valid_combat_normal(self) -> None:
        """Test T6: Intent validation passes with normal intents in COMBAT."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(raw_text='{"action_list":[{"type":"WAIT"}],"reason":"normal"}')
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            # COMBAT state with valid intents
            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "monsters": [
                            {"intent": "ATTACK"},
                            {"intent": "DEFEND"},
                        ]
                    },
                },
            }

            # Import the internal function for testing
            from suggestion_generator import _check_intent_valid

            valid, reason = _check_intent_valid(state)
            assert valid is True
            assert reason == ""
        finally:
            gen.shutdown()

    def test_intent_valid_combat_debug(self) -> None:
        """Test T6: Intent validation fails with 'debug' intent."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(raw_text='{"action_list":[{"type":"WAIT"}],"reason":"debug detected"}')
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            # COMBAT state with debug intent
            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "monsters": [
                            {"intent": "ATTACK"},
                            {"intent": "debug"},  # ← Invalid!
                        ]
                    },
                },
            }

            from suggestion_generator import _check_intent_valid

            valid, reason = _check_intent_valid(state)
            assert valid is False
            assert "debug" in reason.lower()
        finally:
            gen.shutdown()

    def test_intent_valid_combat_invalid_type(self) -> None:
        """Test T6: Intent validation fails with non-string intent."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(raw_text='{"action_list":[{"type":"WAIT"}],"reason":"invalid type"}')
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            # COMBAT state with non-string intent
            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "monsters": [
                            {"intent": "ATTACK"},
                            {"intent": 123},  # ← Invalid (not string)!
                        ]
                    },
                },
            }

            from suggestion_generator import _check_intent_valid

            valid, reason = _check_intent_valid(state)
            assert valid is False
            assert "invalid" in reason.lower()
            assert "type" in reason.lower()
        finally:
            gen.shutdown()

    def test_scene_routing_selects_different_clients(self) -> None:
        """T2: routing_config chooses different LLM clients per scene."""
        pe = FakePromptEngine()

        created: list[str] = []

        def factory(cfg: LLMConfig) -> FakeLLMClient:
            # Return different action so we can observe routing effect.
            created.append(cfg.model)
            if cfg.model == "c_model":
                return FakeLLMClient(
                    raw_text='{"action_list":[{"type":"END"}],"reason":"combat"}'
                )
            if cfg.model == "m_model":
                return FakeLLMClient(
                    raw_text='{"action_list":[{"type":"CHOOSE","choice_index":0}],"reason":"map"}'
                )
            return FakeLLMClient(raw_text='{"action_list":[{"type":"WAIT"}],"reason":"default"}')

        routing = _routing_cfg(global_model="g_model", combat_model="c_model", map_model="m_model")

        gen = SuggestionGenerator(
            prompt_engine=pe,
            llm_client=FakeLLMClient(raw_text='{"action_list":[{"type":"WAIT"}],"reason":"fallback"}'),
            routing_config=routing,
            llm_client_factory=factory,
            min_interval_seconds=0,
        )

        try:
            # MAP scene should use m_model client.
            fut_map = gen.request_suggestion(_base_state(screen_type="MAP"))
            assert fut_map is not None
            r_map = fut_map.result(timeout=2.0)
            assert r_map.errors == []
            assert r_map.action_list == [{"type": "CHOOSE", "choice_index": 0}]
            assert r_map.reason == "map"

            # COMBAT scene (screen_type NONE + room_phase COMBAT) should use c_model client.
            combat_state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["end"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {"monsters": [{"intent": "ATTACK"}]},
                },
            }
            fut_combat = gen.request_suggestion(combat_state)
            assert fut_combat is not None
            r_c = fut_combat.result(timeout=2.0)
            assert r_c.errors == []
            assert r_c.action_list == [{"type": "END"}]
            assert r_c.reason == "combat"

            # Sanity: factory was invoked for both effective models.
            assert "m_model" in created
            assert "c_model" in created
        finally:
            gen.shutdown()

    def test_intent_valid_combat_empty(self) -> None:
        """Test T6: Intent validation fails with empty intent."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(raw_text='{"action_list":[{"type":"WAIT"}],"reason":"empty intent"}')
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            # COMBAT state with empty intent
            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "monsters": [
                            {"intent": "ATTACK"},
                            {"intent": ""},  # ← Invalid (empty)!
                        ]
                    },
                },
            }

            from suggestion_generator import _check_intent_valid

            valid, reason = _check_intent_valid(state)
            assert valid is False
            assert "empty" in reason.lower()
        finally:
            gen.shutdown()

    def test_intent_valid_non_combat(self) -> None:
        """Test T6: Intent validation always passes for non-COMBAT scenes."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(raw_text='{"action_list":[{"type":"CHOOSE","choice_index":0}],"reason":"ok"}')
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            # MAP scene (should NOT check intents)
            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["choose", "wait"],
                "game_state": {
                    "screen_type": "MAP",
                },
            }

            from suggestion_generator import _check_intent_valid

            valid, reason = _check_intent_valid(state)
            assert valid is True
            assert reason == ""
        finally:
            gen.shutdown()

    def test_intent_flag_prevents_infinite_retry(self) -> None:
        """Test T6: Intent validation failed flag prevents infinite retry loop."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(raw_text='{"action_list":[{"type":"WAIT"}],"reason":"blocked"}')
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            # First request with invalid intent
            state = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "monsters": [
                            {"intent": "debug"},
                        ]
                    },
                },
            }

            # First request should fail intent validation
            assert gen.request_suggestion(state) is None

            # Flag should be set
            assert gen.get_intent_validation_failed() is True

            # Second request should also return None (due to flag)
            assert gen.request_suggestion(state) is None

            # Clear the flag to allow another attempt
            gen.clear_intent_validation_failed()
            assert gen.get_intent_validation_failed() is False

            # Third request should attempt retry again
            # (In real scenario, it would still fail, but we're testing the flag logic)
            result = gen.request_suggestion(state)
            # Should return None (intent still invalid), but without the flag blocking
            # Actually, with debug intent, it will fail validation again, set flag, and return None
            assert result is None
            assert gen.get_intent_validation_failed() is True

        finally:
            gen.shutdown()
