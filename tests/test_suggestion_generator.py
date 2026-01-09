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

import json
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
from knowledge_base import KnowledgeBase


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
        coh = _kwargs.get("content_output_handler")
        if callable(coh):
            # In tests we treat content as identical to raw for parsing.
            coh(self.raw_text)
        return self.action, self.reason


class FakeLLMClientSeq:
    """Return a different raw_text per call (used to test retry)."""

    def __init__(self, raw_texts: list[str]) -> None:
        self.raw_texts = list(raw_texts)
        self.calls: list[str] = []

    def generate_suggestion(self, prompt: str, **_kwargs: Any) -> tuple[str, str]:
        self.calls.append(prompt)
        txt = self.raw_texts.pop(0) if self.raw_texts else ""
        roh = _kwargs.get("raw_output_handler")
        if callable(roh):
            roh(txt)
        coh = _kwargs.get("content_output_handler")
        if callable(coh):
            # In tests we treat content as identical to raw for parsing.
            coh(txt)
        return "WAIT", ""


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


def _state_with_deck(
    *, screen_type: str = "MAP", deck: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    s = _base_state(screen_type=screen_type)
    s["game_state"]["deck"] = deck or []
    return s


class TestSuggestionGenerator:
    def test_combat_prompt_includes_turn_history_runtime(self) -> None:
        """Regression: COMBAT prompt rendering must inject v0.4 Turn Memory (`turn_history`).

        The template (`prompts/template_v0.4.md`) renders `{{var:turn_history}}`. Historically the
        LLM-generation path injected only `history_commands`, so Turn Memory appeared empty in
        recorded `prompt_plan_*.md` traces.
        """

        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"ok","plan":"p"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            state: dict[str, Any] = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end", "wait"],
                "game_state": {
                    # Exercise the same inference path as real COMBAT (screen_type NONE).
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "turn": 2,
                        "hand": [],
                        "monsters": [],
                        "player": {"powers": []},
                    },
                },
            }

            # Seed per-turn history so it should appear in the rendered runtime.
            gen._combat_turn_history._turn = 2  # type: ignore[attr-defined]
            gen._combat_turn_history.append("PLAY 1 0", "seeded")  # type: ignore[attr-defined]

            fut = gen.request_suggestion(state)
            assert fut is not None
            _ = fut.result(timeout=2.0)

            assert pe.calls, "Expected prompt_engine.render to be called"
            scene_type, _st, _knowledge, runtime = pe.calls[-1]
            assert scene_type == "COMBAT"
            assert "turn_history" in runtime
            assert isinstance(runtime["turn_history"], list)
            assert runtime[
                "turn_history"
            ], "turn_history should be non-empty when seeded"
        finally:
            gen.shutdown()

    def test_trigger_conditions_skip(self) -> None:
        """Test 1: Trigger conditions prevent task submission when not eligible."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"ok","plan":"wait for more info"}'
        )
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
            raw_text='{"action":{"type":"CHOOSE","choice_index":0},"action_summary":"Chose option 0.","reason":"pick first","plan":"then proceed"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            fut = gen.request_suggestion(_base_state())
            assert fut is not None
            result = fut.result(timeout=2.0)
            assert result.errors == []
            assert result.action == {"type": "CHOOSE", "choice_index": 0}
            assert "pick" in result.reason
            assert "proceed" in result.plan
        finally:
            gen.shutdown()

    def test_missing_action_summary_is_parse_error(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            # v0.4 shape (missing action_summary) must be rejected in v0.5 strict mode
            raw_text='{"action":{"type":"WAIT"},"reason":"ok","plan":"p"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )
        try:
            fut = gen.request_suggestion(_base_state())
            assert fut is not None
            result = fut.result(timeout=2.0)
            assert result.errors
            joined = " ".join(str(e) for e in result.errors)
            assert "action_summary" in joined
        finally:
            gen.shutdown()

    def test_room_history_persists_action_summary(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"CHOOSE","choice_index":0},"action_summary":"Chose option 0.","reason":"ok","plan":"n/a"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )
        try:
            state = _base_state(screen_type="MAP")
            fut = gen.request_suggestion(state)
            assert fut is not None
            r = fut.result(timeout=2.0)
            assert r.errors == []

            _ = gen.render_prompt(state)
            assert pe.calls
            _scene, _state, _knowledge, runtime = pe.calls[-1]
            rh = runtime.get("room_history")
            assert isinstance(rh, list) and rh
            assert rh[0].get("action_summary") == "Chose option 0."
        finally:
            gen.shutdown()

    def test_turn_history_persists_action_summary_for_combat(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"END"},"action_summary":"End the turn.","reason":"ok","plan":"n/a"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )
        try:
            state: dict[str, Any] = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["end", "wait"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "turn": 1,
                        "hand": [],
                        "monsters": [],
                        "player": {"powers": []},
                    },
                },
            }
            fut = gen.request_suggestion(state)
            assert fut is not None
            r = fut.result(timeout=2.0)
            assert r.errors == []

            _ = gen.render_prompt(state)
            assert pe.calls
            scene_type, _st, _knowledge, runtime = pe.calls[-1]
            assert scene_type == "COMBAT"
            th = runtime.get("turn_history")
            assert isinstance(th, list) and th
            assert th[0].get("action_summary") == "End the turn."
        finally:
            gen.shutdown()

    def test_combat_play_has_target_validation_error_triggers_single_retry(
        self,
    ) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClientSeq(
            raw_texts=[
                # attempt1: invalid (has_target=false but includes target_index)
                '{"action":{"type":"PLAY","card_uuid":"u1","target_index":2},"action_summary":"Play card u1 on target 2.","reason":"r","plan":"p"}',
                # attempt2: corrected
                '{"action":{"type":"PLAY","card_uuid":"u1"},"action_summary":"Play card u1.","reason":"r","plan":"p"}',
            ]
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            state: dict[str, Any] = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end", "wait"],
                "game_state": {
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "hand": [
                            {
                                "name": "Bite+",
                                "uuid": "u1",
                                "has_target": False,
                            }
                        ],
                        "monsters": [],
                        "player": {"powers": []},
                    },
                },
            }

            fut = gen.request_suggestion(state)
            assert fut is not None
            result = fut.result(timeout=2.0)

            # Must have retried once.
            assert len(llm.calls) == 2
            assert "CORRECTION REQUIRED" in llm.calls[1]
            assert "previous_action_object" in llm.calls[1]

            assert result.errors == []
            assert result.action == {"type": "PLAY", "card_uuid": "u1"}
        finally:
            gen.shutdown()

    def test_potion_requires_target_mismatch_triggers_single_retry_all_scenes(
        self,
    ) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClientSeq(
            raw_texts=[
                # attempt1: invalid (requires_target=false but includes target_index)
                '{"action":{"type":"POTION","mode":"use","slot":0,"target_index":1},"action_summary":"Use potion in slot 0 on target 1.","reason":"r","plan":"p"}',
                # attempt2: corrected
                '{"action":{"type":"POTION","mode":"use","slot":0},"action_summary":"Use potion in slot 0.","reason":"r","plan":"p"}',
            ]
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            state: dict[str, Any] = _base_state(screen_type="MAP")
            state["available_commands"] = ["potion", "wait"]
            state["game_state"]["potions"] = [
                {
                    "id": "Fire Potion",
                    "name": "Fire Potion",
                    "requires_target": False,
                    "can_use": True,
                    "can_discard": True,
                }
            ]

            fut = gen.request_suggestion(state)
            assert fut is not None
            result = fut.result(timeout=2.0)

            assert len(llm.calls) == 2
            assert "CORRECTION REQUIRED" in llm.calls[1]
            assert "previous_action_object" in llm.calls[1]

            assert result.errors == []
            assert result.action == {"type": "POTION", "mode": "use", "slot": 0}
        finally:
            gen.shutdown()

    def test_command_validation(self) -> None:
        """Test 3: Invalid verb not present in available_commands becomes WAIT."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"PLAY","card_uuid":"u1"},"action_summary":"Play card u1.","reason":"do something","plan":"n/a"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )

        try:
            fut = gen.request_suggestion(_base_state())
            assert fut is not None
            result = fut.result(timeout=2.0)
            assert result.action == {}
            assert result.errors
            assert (
                "not in available_commands" in " ".join(result.errors)
                or "not in available_commands" in result.reason
            )
        finally:
            gen.shutdown()

    def test_newer_state_invalidates_older_task(self) -> None:
        """Test 4: A newer request invalidates an older in-flight task result."""
        gate = threading.Event()
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"CHOOSE","choice_index":0},"action_summary":"Chose option 0.","reason":"ok","plan":"next"}',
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
                assert r1.action == {"type": "CHOOSE", "choice_index": 0}

            # The newest one should be the real action.
            assert r2.errors == []
            assert r2.action == {"type": "CHOOSE", "choice_index": 0}
            assert r2.reason == "ok"
        finally:
            gen.shutdown()

    def test_intent_valid_combat_normal(self) -> None:
        """Test T6: Intent validation passes with normal intents in COMBAT."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"normal","plan":"n/a"}'
        )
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
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"debug detected","plan":"n/a"}'
        )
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
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"invalid type","plan":"n/a"}'
        )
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
                    raw_text='{"action":{"type":"END"},"action_summary":"End the turn.","reason":"combat","plan":"end turn"}'
                )
            if cfg.model == "m_model":
                return FakeLLMClient(
                    raw_text='{"action":{"type":"CHOOSE","choice_index":0},"action_summary":"Chose option 0.","reason":"map","plan":"advance"}'
                )
            return FakeLLMClient(
                raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"default","plan":"n/a"}'
            )

        routing = _routing_cfg(
            global_model="g_model", combat_model="c_model", map_model="m_model"
        )

        gen = SuggestionGenerator(
            prompt_engine=pe,
            llm_client=FakeLLMClient(
                raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"fallback","plan":"n/a"}'
            ),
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
            assert r_map.action == {"type": "CHOOSE", "choice_index": 0}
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
            assert r_c.action == {"type": "END"}
            assert r_c.reason == "combat"

            # Sanity: factory was invoked for both effective models.
            assert "m_model" in created
            assert "c_model" in created
        finally:
            gen.shutdown()

    def test_intent_valid_combat_empty(self) -> None:
        """Test T6: Intent validation fails with empty intent."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"empty intent","plan":"n/a"}'
        )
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
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"CHOOSE","choice_index":0},"action_summary":"Chose option 0.","reason":"ok","plan":"n/a"}'
        )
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
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"blocked","plan":"n/a"}'
        )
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

    def test_deck_summary_needs_update_is_set_on_startup_and_injected_to_runtime(
        self,
    ) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"ok","plan":"n/a"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )
        try:
            state = _state_with_deck(
                screen_type="MAP",
                deck=[
                    {"uuid": "u1", "name": "Strike", "upgrades": 0, "id": "Strike_R"}
                ],
            )
            _ = gen.render_prompt(state)
            assert pe.calls
            _scene, _state, _knowledge, runtime = pe.calls[-1]
            assert runtime.get("deck_summary_needs_update") is True
            assert runtime.get("deck_summary") == ""
        finally:
            gen.shutdown()

    def test_deck_summary_request_updates_memory_and_clears_needs_update(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"memory":{"deck_summary":{"summary":"We are a block deck. Play defensively and scale.","key_cards":["Ghostly Armor"],"archetype":"Defensive block scaling"}}}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )
        try:
            state = _state_with_deck(
                screen_type="MAP",
                deck=[
                    {"uuid": "u1", "name": "Strike", "upgrades": 0, "id": "Strike_R"}
                ],
            )
            fut = gen.request_deck_summary(state)
            assert fut is not None
            r = fut.result(timeout=2.0)
            assert r.errors == []
            assert isinstance(r.deck_summary, dict)
            assert "block deck" in str(r.deck_summary.get("summary", "")).lower()
            assert r.deck_summary.get("key_cards") == ["Ghostly Armor"]
            assert "block" in str(r.deck_summary.get("archetype", "")).lower()

            # Next prompt render should include stored deck_summary and not require update.
            _ = gen.render_prompt(state)
            _scene, _state2, _knowledge, runtime = pe.calls[-1]
            assert runtime.get("deck_summary_needs_update") is False
            assert "block deck" in str(runtime.get("deck_summary", "")).lower()
            assert "archetype:" in str(runtime.get("deck_summary", "")).lower()
        finally:
            gen.shutdown()

    def test_request_suggestion_is_gated_by_deck_summary_update(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"memory":{"deck_summary":{"summary":"ok","key_cards":[]}}}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )
        try:
            state = _state_with_deck(
                screen_type="MAP",
                deck=[
                    {"uuid": "u1", "name": "Strike", "upgrades": 0, "id": "Strike_R"}
                ],
            )
            # First request should be gated (returns None) and triggers a deck summary request.
            fut = gen.request_suggestion(state)
            assert fut is None
            # Ensure the deck summary future completes.
            ds_fut = getattr(gen, "_deck_summary_future", None)
            assert ds_fut is not None
            ds_res = ds_fut.result(timeout=2.0)
            assert getattr(ds_res, "errors", []) == []
        finally:
            gen.shutdown()

    def test_map_summary_is_persisted_and_recomputed_only_on_map(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"ok","plan":"n/a"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )
        try:
            state1: dict[str, Any] = _base_state(screen_type="MAP")
            state1["game_state"]["act"] = 1
            state1["game_state"]["floor"] = 1
            state1["game_state"]["map"] = [
                {"x": 0, "y": 0, "symbol": "M", "children": []}
            ]
            state1["game_state"]["screen_state"] = {
                "next_nodes": [{"x": 0, "y": 0, "symbol": "M"}]
            }

            _ = gen.render_prompt(state1)
            assert pe.calls
            _scene, _state, _knowledge, runtime1 = pe.calls[-1]
            ms1_txt = runtime1.get("map_summary")
            assert isinstance(ms1_txt, str) and ms1_txt.strip()
            ms1 = json.loads(ms1_txt)
            assert ms1.get("floor") == 1
            assert ms1.get("act") == 1
            assert "map_summary" in ms1
            assert ms1.get("map_summary") == {"selected_choice_summary": {}}

            # Non-MAP scene on a new floor should NOT overwrite cached summary (but wrapper floor metadata updates).
            state2: dict[str, Any] = _base_state(screen_type="EVENT")
            state2["game_state"]["act"] = 1
            state2["game_state"]["floor"] = 2
            _ = gen.render_prompt(state2)
            _scene2, _state2, _knowledge2, runtime2 = pe.calls[-1]
            ms2 = json.loads(str(runtime2.get("map_summary") or ""))
            assert ms2.get("floor") == 2
            assert ms2.get("act") == 1
            assert ms2.get("map_summary") == {"selected_choice_summary": {}}

            # Enter MAP on the new floor: should recompute now.
            state3: dict[str, Any] = _base_state(screen_type="MAP")
            state3["game_state"]["act"] = 1
            state3["game_state"]["floor"] = 2
            state3["game_state"]["choice_list"] = ["x=1"]
            state3["game_state"]["map"] = [
                {"x": 1, "y": 0, "symbol": "?", "children": []}
            ]
            state3["game_state"]["screen_state"] = {
                "next_nodes": [{"x": 1, "y": 0, "symbol": "?"}]
            }
            _ = gen.render_prompt(state3)
            _scene3, _state3, _knowledge3, runtime3 = pe.calls[-1]
            ms3 = json.loads(str(runtime3.get("map_summary") or ""))
            assert ms3.get("floor") == 2
            assert ms3.get("act") == 1
            assert ms3.get("map_summary") == {"selected_choice_summary": {}}
        finally:
            gen.shutdown()

    def test_map_selected_choice_is_written_back_after_map_choose(self) -> None:
        """After a MAP CHOOSE, map_summary should include only selected_choice_summary."""
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"CHOOSE","choice_index":0},"action_summary":"Chose option 0.","reason":"pick path","plan":"n/a"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )
        try:
            # MAP state with a single choice.
            map_state: dict[str, Any] = _base_state(screen_type="MAP")
            map_state["available_commands"] = ["choose", "wait"]
            map_state["game_state"]["act"] = 1
            map_state["game_state"]["floor"] = 18
            map_state["game_state"]["choice_list"] = ["x=2"]
            map_state["game_state"]["map"] = [
                {"x": 2, "y": 0, "symbol": "M", "children": []}
            ]
            map_state["game_state"]["screen_state"] = {
                "next_nodes": [{"x": 2, "y": 0, "symbol": "M"}]
            }

            fut = gen.request_suggestion(map_state)
            assert fut is not None
            r = fut.result(timeout=2.0)
            assert r.errors == []
            assert r.action == {"type": "CHOOSE", "choice_index": 0}

            # Next non-MAP state should still carry selected_choice details in map_summary.
            combat_state: dict[str, Any] = _base_state(screen_type="NONE")
            combat_state["game_state"]["room_phase"] = "COMBAT"
            combat_state["game_state"]["act"] = 1
            combat_state["game_state"]["floor"] = 19
            combat_state["available_commands"] = ["wait"]

            _ = gen.render_prompt(combat_state)
            _scene, _state, _knowledge, runtime = pe.calls[-1]
            ms = json.loads(str(runtime.get("map_summary") or ""))
            assert ms.get("floor") == 19  # current floor metadata
            inner = ms.get("map_summary") or {}
            # Only selected_choice_summary should be present under map_summary.
            assert set(inner.keys()) == {"selected_choice_summary"}
            scs = inner.get("selected_choice_summary")
            assert isinstance(scs, dict)
            assert "nearest_specials" in scs
        finally:
            gen.shutdown()

    def test_map_selected_choice_summary_consumes_chosen_node_for_memory(self) -> None:
        """Persisted selected_choice_summary is shifted to 'from_next_step' (children) semantics.

        This prevents downstream scenes from misreading the chosen node as still upcoming
        (e.g. choosing a REST node should not keep nearest_specials.rest=0 in memory).
        """
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"CHOOSE","choice_index":0},"action_summary":"Chose option 0.","reason":"pick rest","plan":"n/a"}'
        )
        gen = SuggestionGenerator(
            prompt_engine=pe, llm_client=llm, min_interval_seconds=0
        )
        try:
            # MAP state: single choice that is a REST node at (0,0).
            map_state: dict[str, Any] = _base_state(screen_type="MAP")
            map_state["available_commands"] = ["choose", "wait"]
            map_state["game_state"][
                "act"
            ] = 4  # act=4 => boss_ready_y=2 in map_summary.py
            map_state["game_state"]["floor"] = 10
            map_state["game_state"]["choice_list"] = ["x=0"]
            map_state["game_state"]["screen_state"] = {
                "next_nodes": [{"x": 0, "y": 0, "symbol": "R"}]
            }
            # Graph:
            # R(0,0) -> M(0,1) -> { M(0,2)->Boss(0,3), E(1,2)->Boss(0,3) }
            map_state["game_state"]["map"] = [
                {"x": 0, "y": 0, "symbol": "R", "children": [{"x": 0, "y": 1}]},
                {
                    "x": 0,
                    "y": 1,
                    "symbol": "M",
                    "children": [{"x": 0, "y": 2}, {"x": 1, "y": 2}],
                },
                {"x": 0, "y": 2, "symbol": "M", "children": [{"x": 0, "y": 3}]},
                {"x": 1, "y": 2, "symbol": "E", "children": [{"x": 0, "y": 3}]},
            ]

            fut = gen.request_suggestion(map_state)
            assert fut is not None
            r = fut.result(timeout=2.0)
            assert r.errors == []
            assert r.action == {"type": "CHOOSE", "choice_index": 0}

            # Next non-MAP state should carry the consumed/shifted summary in memory.
            next_state: dict[str, Any] = _base_state(screen_type="REST")
            next_state["game_state"]["act"] = 4
            next_state["game_state"]["floor"] = 11
            next_state["available_commands"] = ["wait"]

            _ = gen.render_prompt(next_state)
            _scene, _state, _knowledge, runtime = pe.calls[-1]
            ms = json.loads(str(runtime.get("map_summary") or ""))
            inner = ms.get("map_summary") or {}
            scs = inner.get("selected_choice_summary")
            assert isinstance(scs, dict)

            # 1) nearest_specials recomputed from children (so rest is NOT 0 anymore).
            ns = scs.get("nearest_specials") or {}
            assert isinstance(ns, dict)
            assert ns.get("rest") is None
            assert ns.get("elite") == 1

            # 2) paths_to_next_checkpoint no longer starts with the chosen node itself.
            paths = scs.get("paths_to_next_checkpoint") or []
            assert isinstance(paths, list)
            assert paths  # should have at least one path
            first_path = paths[0]
            assert isinstance(first_path, list)
            assert first_path  # should not be empty after dropping start
            assert first_path[0].get("x") == 0 and first_path[0].get("y") == 1

            # 3) to_boss_max_counts subtracts the chosen node symbol contribution (R => rests-1).
            counts = scs.get("to_boss_max_counts") or {}
            assert isinstance(counts, dict)
            assert counts.get("rests") == 0
        finally:
            gen.shutdown()

    def test_render_prompt_injects_v04_knowledge_blocks_for_combat(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"ok","plan":"n/a"}'
        )
        kb = KnowledgeBase()
        # Ensure character_knowledge is non-empty.
        kb.archetypes["ironclad"] = {"core": {"gameplan": "Strength scaling"}}
        # Ensure combat_knowledge_json has useful content.
        kb.cards["strike"] = "Deal 6 damage."
        kb.powers["strength"] = "Increase attack damage."
        kb.powers["artifact"] = "Negate debuffs."

        gen = SuggestionGenerator(
            prompt_engine=pe,
            llm_client=llm,
            knowledge_base=kb,
            min_interval_seconds=0,
        )
        try:
            state: dict[str, Any] = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end", "wait"],
                "game_state": {
                    # screen_type NONE but room_phase COMBAT should infer COMBAT.
                    "screen_type": "NONE",
                    "room_phase": "COMBAT",
                    "class": "IRONCLAD",
                    "relics": [{"name": "Burning Blood"}],
                    "potions": [{"id": "Potion Slot", "name": "Potion Slot"}],
                    "combat_state": {
                        "hand": [{"name": "Strike", "uuid": "u1"}],
                        "player": {"powers": [{"name": "Strength"}]},
                        "monsters": [
                            {"intent": "ATTACK", "powers": [{"name": "Artifact"}]}
                        ],
                    },
                },
            }
            prompt = gen.render_prompt(state)
            assert prompt is not None
            assert pe.calls
            _scene, _state, knowledge, _runtime = pe.calls[-1]

            assert isinstance(knowledge.get("relevant_knowledge"), str)
            assert knowledge.get("relevant_knowledge", "").strip() != ""
            assert "Strike" in knowledge.get("relevant_knowledge", "")

            assert isinstance(knowledge.get("character_knowledge"), str)
            assert knowledge.get("character_knowledge", "").strip() != ""

            assert isinstance(knowledge.get("combat_knowledge_json"), dict)
            assert "card_descriptions" in knowledge.get("combat_knowledge_json", {})
        finally:
            gen.shutdown()

    def test_render_prompt_injects_monster_knowledge_for_combat(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"ok","plan":"n/a"}'
        )
        kb = KnowledgeBase()
        kb.enemies["spike slime (s)"] = {
            "name": "Spike Slime (S)",
            "hp_range": [10, 12],
            "skills": [],
            "notes": [],
            "enemy_strategy": "test",
        }
        kb.enemies["acid slime (m)"] = {
            "name": "Acid Slime (M)",
            "hp_range": [28, 32],
            "skills": [],
            "notes": [],
            "enemy_strategy": "test",
        }

        gen = SuggestionGenerator(
            prompt_engine=pe,
            llm_client=llm,
            knowledge_base=kb,
            min_interval_seconds=0,
        )
        try:
            state: dict[str, Any] = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end", "wait"],
                "game_state": {
                    "screen_type": "COMBAT",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "hand": [],
                        "player": {"powers": []},
                        "monsters": [
                            {
                                "name": "Spike Slime (S)",
                                "intent": "ATTACK",
                                "powers": [],
                                "is_gone": False,
                            },
                            {
                                "name": "Acid Slime (M)",
                                "intent": "ATTACK",
                                "powers": [],
                                "is_gone": False,
                            },
                        ],
                    },
                },
            }
            prompt = gen.render_prompt(state)
            assert prompt is not None
            assert pe.calls
            _scene, _state, knowledge, _runtime = pe.calls[-1]
            ckj = knowledge.get("combat_knowledge_json")
            assert isinstance(ckj, dict)
            mk = ckj.get("monster_knowledge")
            assert isinstance(mk, dict)
            assert "Spike Slime (S)" in mk
            assert "Acid Slime (M)" in mk
        finally:
            gen.shutdown()

    def test_combat_unknown_monster_returns_errors_and_skips_llm(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"ok","plan":"n/a"}'
        )
        kb = KnowledgeBase()

        gen = SuggestionGenerator(
            prompt_engine=pe,
            llm_client=llm,
            knowledge_base=kb,
            min_interval_seconds=0,
        )
        try:
            state: dict[str, Any] = {
                "ready_for_command": True,
                "in_game": True,
                "available_commands": ["play", "end", "wait"],
                "game_state": {
                    "screen_type": "COMBAT",
                    "room_phase": "COMBAT",
                    "combat_state": {
                        "hand": [],
                        "player": {"powers": []},
                        "monsters": [
                            {
                                "name": "Totally Unknown Monster",
                                "intent": "ATTACK",
                                "powers": [],
                                "is_gone": False,
                            }
                        ],
                    },
                },
            }
            fut = gen.request_suggestion(state)
            assert fut is not None
            r = fut.result(timeout=2.0)
            assert isinstance(r.errors, list)
            assert r.errors
            assert any("Missing enemy knowledge" in str(e) for e in r.errors)

            # Must not call prompt engine nor LLM when failing fast.
            assert pe.calls == []
            assert llm.calls == []
        finally:
            gen.shutdown()

    def test_render_prompt_injects_character_knowledge_for_non_combat(self) -> None:
        pe = FakePromptEngine()
        llm = FakeLLMClient(
            raw_text='{"action":{"type":"WAIT"},"action_summary":"Wait.","reason":"ok","plan":"n/a"}'
        )
        kb = KnowledgeBase()
        kb.archetypes["ironclad"] = {"core": {"gameplan": "Strength scaling"}}
        kb.cards["strike"] = "Deal 6 damage."

        gen = SuggestionGenerator(
            prompt_engine=pe,
            llm_client=llm,
            knowledge_base=kb,
            min_interval_seconds=0,
        )
        try:
            state = _base_state(screen_type="MAP")
            state["game_state"]["class"] = "IRONCLAD"
            prompt = gen.render_prompt(state)
            assert prompt is not None
            assert pe.calls
            _scene, _state, knowledge, _runtime = pe.calls[-1]

            assert isinstance(knowledge.get("relevant_knowledge"), str)
            assert isinstance(knowledge.get("character_knowledge"), str)
            assert knowledge.get("character_knowledge", "").strip() != ""
            # Non-combat should not inject combat_knowledge_json
            assert "combat_knowledge_json" not in knowledge
        finally:
            gen.shutdown()
