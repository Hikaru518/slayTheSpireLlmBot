"""
Test prompt_engine module functionality (v0.2 T3)

Test coverage:
1. PromptEngine.render() includes v0.4 template sections in order
2. Scene type selection aligns with CommunicationMod screen_type strings (case-insensitive)
3. Missing fields do not crash rendering (defaults applied)
4. Knowledge payload fills `relevant_knowledge` section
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
        """Test 1: Ensure v0.4 template section ordering (static first, state later)."""
        engine = PromptEngine()
        prompt = engine.render(scene_type="COMBAT", state={}, knowledge={})

        assert "## === STATIC INSTRUCTIONS ===" in prompt
        assert "## === STATE ===" in prompt
        assert prompt.index("## === STATIC INSTRUCTIONS ===") < prompt.index("## === STATE ===")

    def test_combat_includes_gameplay_knowledge_block(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(scene_type="COMBAT", state={}, knowledge={})
        # Included from markdown files under game_knowledge/gameplay/
        assert "# Cards" in prompt
        assert "# Debuff" in prompt
        assert prompt.index("# Cards") < prompt.index("# Debuff")

    def test_map_includes_map_state_spec_in_static(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(scene_type="MAP", state={}, knowledge={})
        assert (
            "BEGIN QUOTED FILE: game_knowledge/communication_mod_protocal/MAP_STATE_SPEC.md"
            in prompt
        )
        # Should appear in the STATE SPEC section.
        assert "## === STATE SPEC ===" in prompt

    def test_shop_screen_includes_shop_screen_state_spec_in_static(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(scene_type="SHOP_SCREEN", state={}, knowledge={})
        assert "Shop Screen State Specification" in prompt
        assert "## === STATE SPEC ===" in prompt

    def test_grid_includes_grid_state_spec_in_static(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(scene_type="GRID", state={}, knowledge={})
        assert "Grid State Specification" in prompt
        assert "## === STATE SPEC ===" in prompt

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
        assert "#### Map Summary" in prompt
        # Map summary is injected as JSON text
        assert '"map_summary"' in prompt

    def test_runtime_map_summary_overrides_computed(self) -> None:
        engine = PromptEngine()
        # Provide a state that would normally compute a non-empty map_summary.
        state = {
            "game_state": {
                "act": 1,
                "floor": 1,
                "screen_type": "MAP",
                "choice_list": ["x=0"],
                "screen_state": {"next_nodes": [{"x": 0, "y": 0, "symbol": "M"}]},
                "map": [{"x": 0, "y": 0, "symbol": "M", "children": []}],
            }
        }
        prompt = engine.render(
            scene_type="MAP",
            state=state,
            knowledge={},
            runtime={"map_summary": "OVERRIDE_MAP_SUMMARY"},
        )
        assert "#### Map Summary" in prompt
        # MAP scene should ignore runtime memory map_summary and always compute per-choice summary.
        assert "OVERRIDE_MAP_SUMMARY" not in prompt
        assert '"map_summary"' in prompt

    def test_deck_summary_is_injected_into_prompt(self) -> None:
        engine = PromptEngine()
        prompt = engine.render(
            scene_type="MAP",
            state={},
            knowledge={},
            runtime={"deck_summary": "We are a strength scaling deck."},
        )
        assert "#### Deck Summary" in prompt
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
        """Prompt should embed the full state JSON (pretty) in the STATE section."""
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
        assert "## === STATE ===" in prompt
        assert '"screen_type": "MAP"' in prompt
        assert "## === RELEVANT KNOWLEDGE ===" in prompt
        assert "Deal 6 damage" in prompt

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
        assert "## === STATE ===" in prompt
        assert '"game_state": {}' in prompt

    def test_knowledge_rendering_string(self) -> None:
        """Test 4: `knowledge['relevant_knowledge']` string is used as-is (non-COMBAT scenes)."""
        engine = PromptEngine()
        knowledge = {"relevant_knowledge": "cards:\n- Strike: Deal 6 damage."}
        prompt = engine.render(scene_type="MAP", state={}, knowledge=knowledge)
        assert "## === RELEVANT KNOWLEDGE ===" in prompt
        assert "Deal 6 damage" in prompt

    def test_card_reward_renders_cards(self) -> None:
        """CARD_REWARD prompt should include the state JSON (which includes reward cards)."""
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
        assert "## === STATE ===" in prompt
        assert "Wild Strike" in prompt
        assert "Inflame" in prompt
