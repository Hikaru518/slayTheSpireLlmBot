"""
Test prompt_engine module functionality (v0.2 T3)

Test coverage:
1. PromptEngine.render() keeps static instructions before dynamic context (KV-cache friendly)
2. Scene type selection aligns with CommunicationMod screen_type strings (case-insensitive)
3. Missing fields do not crash rendering (defaults applied)
4. Knowledge payload fills `{relevant_knowledge}` section
5. All known CommunicationMod screen_type values are covered by explicit templates
"""

from __future__ import annotations

from pathlib import Path
import json
import sys
from typing import Any

import pytest

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))
from prompt_engine import PromptEngine


class TestPromptEngine:
    def test_static_before_dynamic(self) -> None:
        """Test 1: Ensure KV-cache friendly ordering (static first, dynamic last)."""
        engine = PromptEngine()
        prompt = engine.render(scene_type="COMBAT", state={}, knowledge={})

        assert "=== STATIC INSTRUCTIONS" in prompt
        assert "=== DYNAMIC CONTEXT" in prompt
        assert prompt.index("=== STATIC INSTRUCTIONS") < prompt.index(
            "=== DYNAMIC CONTEXT"
        )

    def test_combat_includes_gameplay_knowledge_block(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(scene_type="COMBAT", state={}, knowledge={})
        assert "=== GAMEPLAY KNOWLEDGE (REFERENCE; quoted) ===" in prompt
        # Ensure filename ordering is stable (Cards.md before Debuff.md)
        assert "BEGIN QUOTED FILE: game_knowledge/gameplay/Cards.md" in prompt
        assert "BEGIN QUOTED FILE: game_knowledge/gameplay/Debuff.md" in prompt
        assert prompt.index("game_knowledge/gameplay/Cards.md") < prompt.index(
            "game_knowledge/gameplay/Debuff.md"
        )

    def test_map_includes_map_state_spec_in_static(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(scene_type="MAP", state={}, knowledge={})
        assert (
            "BEGIN QUOTED FILE: game_knowledge/communication_mod_protocal/MAP_STATE_SPEC.md"
            in prompt
        )
        # It should be part of static instructions (KV-cache friendly), before dynamic context.
        assert prompt.index("MAP_STATE_SPEC.md") < prompt.index("=== DYNAMIC CONTEXT")

    def test_shop_screen_includes_shop_screen_state_spec_in_static(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(scene_type="SHOP_SCREEN", state={}, knowledge={})
        assert "Shop Screen State Specification" in prompt
        assert prompt.index("Shop Screen State Specification") < prompt.index(
            "=== DYNAMIC CONTEXT"
        )

    def test_grid_includes_grid_state_spec_in_static(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(scene_type="GRID", state={}, knowledge={})
        assert "Grid State Specification" in prompt
        assert prompt.index("Grid State Specification") < prompt.index("=== DYNAMIC CONTEXT")

    def test_map_includes_map_summary_in_dynamic(self) -> None:
        engine = PromptEngine()
        state = {
            "game_state": {
                "act": 1,
                "floor": 1,
                "screen_type": "MAP",
                "choice_list": ["x=0", "x=1"],
                "screen_state": {
                    "next_nodes": [
                        {"x": 0, "y": 0, "symbol": "M"},
                        {"x": 1, "y": 0, "symbol": "?"},
                    ]
                },
                "map": [
                    {"x": 0, "y": 0, "symbol": "M", "children": [{"x": 0, "y": 1}]},
                    {"x": 1, "y": 0, "symbol": "?", "children": [{"x": 1, "y": 1}]},
                    {
                        "x": 0,
                        "y": 1,
                        "symbol": "R",
                        "children": [{"x": 0, "y": 2}, {"x": 1, "y": 2}],
                    },
                    {
                        "x": 1,
                        "y": 1,
                        "symbol": "$",
                        "children": [{"x": 1, "y": 2}, {"x": 2, "y": 2}],
                    },
                    {"x": 0, "y": 2, "symbol": "E", "children": []},
                    {"x": 1, "y": 2, "symbol": "M", "children": []},
                    {"x": 2, "y": 2, "symbol": "R", "children": []},
                ],
            }
        }
        prompt = engine.render(scene_type="MAP", state=state, knowledge={})
        assert "=== DYNAMIC CONTEXT" in prompt
        assert "map_summary (json):" in prompt
        assert prompt.index("map_summary (json):") > prompt.index("=== DYNAMIC CONTEXT")
        assert prompt.index("map_summary (json):") < prompt.index("state_json (raw, pretty):")

    def test_combat_includes_history_command_block(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(
            scene_type="COMBAT",
            state={},
            knowledge={},
            runtime={
                "history_commands": [
                    {"action": "PLAY 1", "reason": "try strike"},
                    {"action": "END", "reason": "no good plays"},
                ]
            },
        )
        assert "history_command" in prompt
        # JSON list (compact)
        assert (
            '[{"action":"PLAY 1","reason":"try strike"},{"action":"END","reason":"no good plays"}]'
            in prompt
        )

    def test_combat_reward_includes_reward_history_block(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(
            scene_type="COMBAT_REWARD",
            state={},
            knowledge={},
            runtime={
                "reward_history": [
                    {"action": "CHOOSE card", "reason": "pick a card reward"}
                ]
            },
        )
        assert "reward_history" in prompt
        assert '[{"action":"CHOOSE card","reason":"pick a card reward"}]' in prompt

    def test_shop_screen_includes_shop_history_block(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(
            scene_type="SHOP_SCREEN",
            state={},
            knowledge={},
            runtime={
                "shop_history": [
                    {
                        "scene": "SHOP_SCREEN",
                        "actions": ["CHOOSE 0", "LEAVE"],
                        "reason": "buy then leave",
                    }
                ]
            },
        )
        assert "shop_history" in prompt
        assert (
            '[{"actions":["CHOOSE 0","LEAVE"],"reason":"buy then leave","scene":"SHOP_SCREEN"}]'
            in prompt
        )

    def test_shop_room_includes_shop_history_block(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(
            scene_type="SHOP_ROOM",
            state={},
            knowledge={},
            runtime={
                "shop_history": [
                    {
                        "scene": "SHOP_ROOM",
                        "actions": ["CHOOSE 1"],
                        "reason": "enter shop",
                    }
                ]
            },
        )
        assert "shop_history" in prompt
        assert (
            '[{"actions":["CHOOSE 1"],"reason":"enter shop","scene":"SHOP_ROOM"}]' in prompt
        )

    def test_card_reward_does_not_include_reward_history_block(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(
            scene_type="CARD_REWARD",
            state={},
            knowledge={},
            runtime={
                "reward_history": [
                    {"action": "CHOOSE 0", "reason": "would be shown only in COMBAT_REWARD"}
                ]
            },
        )
        assert "reward_history (reward flow" not in prompt

    def test_deck_summary_is_injected_into_prompt(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(
            scene_type="MAP",
            state={},
            knowledge={},
            runtime={"deck_summary": "We are a strength scaling deck."},
        )
        assert "deck_summary (memory):" in prompt
        assert "strength scaling deck" in prompt.lower()

    def test_deck_summary_scene_renders_dedicated_prompt(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(
            scene_type="DECK_SUMMARY",
            state={"game_state": {"deck": [{"name": "Strike", "upgrades": 0, "id": "Strike_R"}]}},
            knowledge={},
            runtime={"deck_summary": "", "deck_change_notes": "deck_change_notes: initial"},
        )
        assert "Scene: DECK_SUMMARY" in prompt
        assert "=== STATIC INSTRUCTIONS (DECK SUMMARY) ===" in prompt
        assert "deck_cards_by_name" in prompt
        # Should enforce the dedicated output shape.
        assert '{"memory":{"deck_summary":{"summary"' in prompt.replace(" ", "")

    def test_raw_state_mode_includes_full_state_json(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Raw-state mode should embed the full state JSON (pretty) in dynamic context."""
        monkeypatch.setenv("STS_PROMPT_CONTEXT_MODE", "raw_state")
        engine = PromptEngine()
        state = {
            "ready_for_command": True,
            "in_game": True,
            "available_commands": ["wait"],
            "game_state": {"screen_type": "MAP", "current_hp": 10, "max_hp": 20},
        }
        prompt = engine.render(
            scene_type="MAP",
            state=state,
            knowledge={"relevant_knowledge": "cards:\n- Strike: Deal 6 damage."},
        )
        assert "state_json (raw, pretty):" in prompt
        assert '"screen_type": "MAP"' in prompt
        # Non-COMBAT scenes still include knowledge block.
        assert "relevant_knowledge:" in prompt
        assert "Deal 6 damage" in prompt

    def test_combat_omits_structured_combat_context(self) -> None:
        """COMBAT prompt should not include any structured summary block."""
        engine = PromptEngine()
        prompt = engine.render(
            scene_type="COMBAT",
            state={
                "game_state": {"screen_type": "COMBAT", "combat_state": {"turn": 1}}
            },
            knowledge={},
            runtime={"history_commands": []},
        )
        assert "history_command" in prompt
        assert "state_json (raw, pretty):" in prompt
        assert ("combat" + "_context") not in prompt

    def test_prompt_max_tokens_guardrail(self) -> None:
        engine = PromptEngine(prompt_max_tokens=10)
        with pytest.raises(ValueError):
            engine.render(scene_type="COMBAT", state={}, knowledge={})

    @pytest.mark.parametrize(
        "scene_type,expected_scene_line",
        [
            ("COMBAT", "Scene: COMBAT"),
            ("combat", "Scene: COMBAT"),
            ("MAP", "Scene: MAP"),
            ("map", "Scene: MAP"),
            ("SHOP_SCREEN", "Scene: SHOP_SCREEN"),
            ("shop_screen", "Scene: SHOP_SCREEN"),
            ("CARD_REWARD", "Scene: CARD_REWARD"),
            # Known CommunicationMod screen_type values (API_REFERENCE.md)
            ("EVENT", "Scene: EVENT"),
            ("CHEST", "Scene: CHEST"),
            ("SHOP_ROOM", "Scene: SHOP_ROOM"),
            ("REST", "Scene: REST"),
            ("COMBAT_REWARD", "Scene: COMBAT_REWARD"),
            ("BOSS_REWARD", "Scene: BOSS_REWARD"),
            ("GRID", "Scene: GRID"),
            ("HAND_SELECT", "Scene: HAND_SELECT"),
            ("GAME_OVER", "Scene: GAME_OVER"),
            ("COMPLETE", "Scene: COMPLETE"),
            ("NONE", "Scene: NONE"),
        ],
    )
    def test_scene_type_alignment(
        self, scene_type: str, expected_scene_line: str
    ) -> None:
        """Test 2: Template selection follows CommunicationMod screen_type strings."""
        engine = PromptEngine()
        prompt = engine.render(scene_type=scene_type, state={}, knowledge={})
        assert expected_scene_line in prompt

    def test_missing_fields_safe_defaults(self) -> None:
        """Test 3: Missing / partial state doesn't crash, renders N/A defaults."""
        engine = PromptEngine()
        prompt = engine.render(scene_type="MAP", state={"game_state": {}}, knowledge={})
        # Raw-state dynamic context should still render safely even with partial state.
        assert "state_json (raw, pretty):" in prompt
        assert '"game_state": {}' in prompt

    def test_knowledge_rendering_string(self) -> None:
        """Test 4: `knowledge['relevant_knowledge']` string is used as-is (non-COMBAT scenes)."""
        engine = PromptEngine()
        knowledge = {"relevant_knowledge": "cards:\n- Strike: Deal 6 damage."}
        prompt = engine.render(scene_type="MAP", state={}, knowledge=knowledge)
        assert "relevant_knowledge:" in prompt
        assert "Deal 6 damage" in prompt

    def test_card_reward_renders_cards(self) -> None:
        """Test 5: CARD_REWARD renders reward cards from game_state.screen_state.cards."""
        engine = PromptEngine()
        state: dict[str, Any] = {
            "ready_for_command": True,
            "in_game": True,
            "available_commands": ["choose", "skip"],
            "game_state": {
                "class": "IRONCLAD",
                "current_hp": 50,
                "max_hp": 80,
                "screen_type": "CARD_REWARD",
                "screen_state": {
                    "skip_available": True,
                    "cards": [
                        {
                            "name": "Wild Strike",
                            "cost": 1,
                            "type": "ATTACK",
                            "rarity": "COMMON",
                            "upgrades": 0,
                            "id": "Wild Strike",
                        },
                        {
                            "name": "Inflame",
                            "cost": 1,
                            "type": "POWER",
                            "rarity": "UNCOMMON",
                            "upgrades": 0,
                            "id": "Inflame",
                        },
                    ],
                },
            },
        }
        prompt = engine.render(scene_type="CARD_REWARD", state=state, knowledge={})
        assert "card_rewards:" in prompt
        assert "Wild Strike" in prompt
        assert "Inflame" in prompt
