"""prompt_engine.py (v0.2 T3)

Prompt template engine that renders an LLM prompt from:
- the current CommunicationMod game state (`state`)
- optional domain knowledge (`knowledge`)

Key design goal:
- KV cache friendly: put static instructions first; append dynamic context (state/knowledge) last.

Scene type alignment:
- `scene_type` should match CommunicationMod's `game_state.screen_type` string (e.g. COMBAT, MAP,
  SHOP_SCREEN, CARD_REWARD ...). We normalize for casing/whitespace only.

CommunicationMod screen_type reference (as of API_REFERENCE.md):
- EVENT, CHEST, SHOP_ROOM, REST, CARD_REWARD, COMBAT_REWARD, MAP, BOSS_REWARD, SHOP_SCREEN,
  GRID, HAND_SELECT, GAME_OVER, COMPLETE, NONE
"""

from __future__ import annotations

import json
from typing import Any


def _norm_scene_type(scene_type: str | None) -> str:
    """Normalize CommunicationMod screen_type (case/whitespace only)."""

    if not isinstance(scene_type, str) or not scene_type.strip():
        return "UNKNOWN"
    return scene_type.strip().upper()


def _as_json(v: Any) -> str:
    try:
        return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    except Exception:
        return str(v)


def _safe_str(v: Any, default: str = "N/A") -> str:
    if v is None:
        return default
    try:
        s = str(v)
        return s if s.strip() else default
    except Exception:
        return default


def _safe_list(v: Any) -> list[Any]:
    return v if isinstance(v, list) else []


def _safe_dict(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _format_card_list(cards: list[Any]) -> str:
    if not cards:
        return "N/A"
    lines: list[str] = []
    for i, c in enumerate(cards):
        if not isinstance(c, dict):
            lines.append(f"- [{i}] {_safe_str(c)}")
            continue
        name = _safe_str(c.get("name"))
        cost = _safe_str(c.get("cost"))
        ctype = _safe_str(c.get("type"))
        rarity = _safe_str(c.get("rarity"))
        upgrades = _safe_str(c.get("upgrades"))
        cid = _safe_str(c.get("id"))
        lines.append(
            f"- [{i}] {name} (cost={cost}, type={ctype}, rarity={rarity}, upgrades={upgrades}, id={cid})"
        )
    return "\n".join(lines)


def _format_relic_list(relics: list[Any]) -> str:
    if not relics:
        return "N/A"
    lines: list[str] = []
    for i, r in enumerate(relics):
        if not isinstance(r, dict):
            lines.append(f"- [{i}] {_safe_str(r)}")
            continue
        name = _safe_str(r.get("name"))
        rid = _safe_str(r.get("id"))
        counter = r.get("counter")
        if counter is None:
            lines.append(f"- [{i}] {name} (id={rid})")
        else:
            lines.append(f"- [{i}] {name} (id={rid}, counter={counter})")
    return "\n".join(lines)


def _format_potion_list(potions: list[Any]) -> str:
    if not potions:
        return "N/A"
    lines: list[str] = []
    for i, p in enumerate(potions):
        if not isinstance(p, dict):
            lines.append(f"- [{i}] {_safe_str(p)}")
            continue
        name = _safe_str(p.get("name"))
        pid = _safe_str(p.get("id"))
        can_use = _safe_str(p.get("can_use"))
        can_discard = _safe_str(p.get("can_discard"))
        requires_target = _safe_str(p.get("requires_target"))
        lines.append(
            f"- [{i}] {name} (id={pid}, can_use={can_use}, can_discard={can_discard}, requires_target={requires_target})"
        )
    return "\n".join(lines)


class PromptEngine:
    """Prompt renderer for CommunicationMod screen types.
    
    Each scene type has its own dedicated render method (e.g., _render_combat, _render_map)
    for easy maintenance and customization.
    """

    def __init__(self) -> None:
        # Scene renderer registry: maps normalized scene_type -> render method
        self._renderers: dict[str, Any] = {
            "COMBAT": self._render_combat,
            "MAP": self._render_map,
            "SHOP_SCREEN": self._render_shop_screen,
            "CARD_REWARD": self._render_card_reward,
            "COMBAT_REWARD": self._render_combat_reward,
            "EVENT": self._render_event,
            "CHEST": self._render_chest,
            "SHOP_ROOM": self._render_shop_room,
            "REST": self._render_rest,
            "BOSS_REWARD": self._render_boss_reward,
            "GRID": self._render_grid,
            "HAND_SELECT": self._render_hand_select,
            "GAME_OVER": self._render_game_over,
            "COMPLETE": self._render_complete,
            "NONE": self._render_none,
        }

    def render(
        self, scene_type: str, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render a prompt for an exact CommunicationMod screen_type string.

        Args:
            scene_type: CommunicationMod's `game_state.screen_type` (e.g. COMBAT, MAP, SHOP_SCREEN).
            state: Full state dict from CommunicationMod (top-level JSON line).
            knowledge: Optional knowledge payload (can be empty). If it contains a string key
                `relevant_knowledge`, it will be used directly; otherwise we format the dict.
        """
        st = _norm_scene_type(scene_type)
        renderer = self._renderers.get(st, self._render_generic)
        return renderer(state, knowledge)

    # ============================================================================
    # Shared helper methods
    # ============================================================================

    def _get_static_instructions(self) -> str:
        """Get the static instruction block (KV-cache friendly, shared across scenes)."""
        return "\n".join(
            [
                "=== STATIC INSTRUCTIONS (KV-cache friendly) ===",
                "You are an AI assistant playing Slay the Spire.",
                "You must suggest exactly ONE next command.",
                "",
                "Output format (strict):",
                'Return ONLY a JSON object: {"action": "<COMMAND>", "reason": "<SHORT_REASON>"}.',
                "Do NOT include markdown code fences.",
                "",
                "Command Specifications (authoritative: CommunicationMod/docs/API_REFERENCE.md):",
                "- Commands are case-insensitive, but you should output canonical command text.",
                "- Only use commands that appear in available_commands (case-insensitive).",
                "",
                "- START <PlayerClass> [AscensionLevel] [Seed]",
                "  - PlayerClass: IRONCLAD | SILENT (or THE_SILENT) | DEFECT | WATCHER",
                "  - AscensionLevel: 0-20 (optional), Seed: optional",
                "",
                "- PLAY <CardIndex> [TargetIndex]",
                "  - CardIndex is 1-based for hand positions; special case: 0 means the 10th card.",
                "  - TargetIndex is 0-based (only for cards requiring a target).",
                "",
                "- END",
                "",
                "- CHOOSE <ChoiceIndex> OR CHOOSE <ChoiceName>",
                "  - ChoiceIndex is 0-based.",
                "  - ChoiceName must match an entry in choice_list (when present).",
                "",
                "- POTION <use|discard> <PotionSlot> [TargetIndex]",
                "  - PotionSlot is 0-based; TargetIndex is 0-based when required.",
                "",
                "- PROCEED / CONFIRM",
                "- RETURN / SKIP / CANCEL / LEAVE (equivalent cancel/back actions)",
                "",
                "- KEY <KeyName> [TimeoutFrames]",
                "  - Common keys include: CONFIRM, CANCEL, MAP, DECK, DRAW_PILE, DISCARD_PILE, EXHAUST_PILE, END_TURN, UP/DOWN/LEFT/RIGHT, CARD_1..CARD_10",
                "",
                "- CLICK <left|right> <X> <Y> [TimeoutFrames]",
                "  - X,Y are normalized to 1920x1080 and scaled by the mod.",
                "",
                "- WAIT <TimeoutFrames>",
                "- STATE",
                "",
                "Command rules:",
                "- If you are unsure, choose action WAIT.",
                "",
                "Important:",
                "- The dynamic context below can be very long; focus on what matters.",
                "- Prefer safe, valid commands over risky ones.",
            ]
        )

    def _render_common_state_info(self, state: dict[str, Any]) -> str:
        """Extract and format common state information (player, relics, potions, etc.)."""
        state = _safe_dict(state)
        game_state = _safe_dict(state.get("game_state"))

        return "\n".join(
            [
                "player:",
                f"- class: {_safe_str(game_state.get('class'))}",
                f"- hp: {_safe_str(game_state.get('current_hp'))}/{_safe_str(game_state.get('max_hp'))}",
                f"- gold: {_safe_str(game_state.get('gold'))}",
                f"- floor: {_safe_str(game_state.get('floor'))}",
                f"- act: {_safe_str(game_state.get('act'))}",
                "",
                "relics:",
                _format_relic_list(_safe_list(game_state.get("relics"))),
                "",
                "potions:",
                _format_potion_list(_safe_list(game_state.get("potions"))),
            ]
        )

    def _render_knowledge_block(self, knowledge: dict[str, Any]) -> str:
        """Render the knowledge block."""
        knowledge = _safe_dict(knowledge)
        # Allow callers to pre-render knowledge as a string (e.g., from KnowledgeBase helpers).
        rk = knowledge.get("relevant_knowledge")
        if isinstance(rk, str) and rk.strip():
            rendered = rk.strip()
        else:
            rendered = _as_json(knowledge).strip()

        return "\n".join(
            [
                "relevant_knowledge:",
                rendered if rendered else "N/A",
            ]
        )

    def _build_prompt(
        self,
        scene_instructions: str,
        state: dict[str, Any],
        knowledge: dict[str, Any],
        extra_state_lines: list[str] | None = None,
    ) -> str:
        """Build a complete prompt from components.
        
        Args:
            scene_instructions: Scene-specific instructions/goals.
            state: Full state dict.
            knowledge: Knowledge payload.
            extra_state_lines: Additional state-specific lines to append.
        """
        state = _safe_dict(state)
        game_state = _safe_dict(state.get("game_state"))

        # Common state info
        common_info = self._render_common_state_info(state)

        # State header
        available_commands = _safe_list(state.get("available_commands"))
        state_header = "\n".join(
            [
                f"screen_type: {_safe_str(game_state.get('screen_type'))}",
                f"ready_for_command: {_safe_str(state.get('ready_for_command'))}",
                f"in_game: {_safe_str(state.get('in_game'))}",
                f"available_commands: {', '.join(str(x) for x in available_commands) if available_commands else 'N/A'}",
            ]
        )

        # Extra state lines (scene-specific)
        extra = extra_state_lines or []
        if extra:
            state_block = "\n".join([state_header, "", common_info, ""] + extra)
        else:
            state_block = "\n".join([state_header, "", common_info])

        # Knowledge block
        knowledge_block = self._render_knowledge_block(knowledge)

        # Combine all parts
        return (
            "\n\n".join(
                [
                    self._get_static_instructions(),
                    scene_instructions,
                    "=== DYNAMIC CONTEXT (NOT cache-friendly) ===",
                    state_block,
                    knowledge_block,
                ]
            ).strip()
            + "\n"
        )

    # ============================================================================
    # Scene-specific render methods
    # ============================================================================

    def _render_combat(self, state: dict[str, Any], knowledge: dict[str, Any]) -> str:
        """Render prompt for COMBAT scene."""
        game_state = _safe_dict(state.get("game_state"))
        combat_state = game_state.get("combat_state")

        scene_instructions = "\n".join(
            [
                "Scene: COMBAT",
                "Goal: win the fight while preserving HP and resources.",
                "If PLAY is available, you may play a card by index/target per available command spec.",
                "If END is available and no better play exists, end the turn.",
            ]
        )

        extra_lines: list[str] = []
        if combat_state is not None:
            extra_lines.append("combat_state (raw json):")
            extra_lines.append(_as_json(combat_state)[:4000])

        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("")
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_map(self, state: dict[str, Any], knowledge: dict[str, Any]) -> str:
        """Render prompt for MAP scene."""
        game_state = _safe_dict(state.get("game_state"))
        nodes = _safe_list(game_state.get("map"))

        scene_instructions = "\n".join(
            [
                "Scene: MAP",
                "Goal: choose the next node/path.",
                "Use choice_list / map nodes info if present.",
            ]
        )

        extra_lines: list[str] = []
        if nodes:
            extra_lines.append("map_nodes (raw json):")
            extra_lines.append(_as_json(nodes)[:4000])

        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("")
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_shop_screen(
        self, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render prompt for SHOP_SCREEN scene."""
        scene_instructions = "\n".join(
            [
                "Scene: SHOP_SCREEN",
                "Goal: buy strong items/cards/relics within gold constraints, or leave.",
                "Be mindful of potion slots and remove-card costs if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_card_reward(
        self, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render prompt for CARD_REWARD scene."""
        game_state = _safe_dict(state.get("game_state"))
        screen_state = _safe_dict(game_state.get("screen_state"))
        cards = _safe_list(screen_state.get("cards"))

        scene_instructions = "\n".join(
            [
                "Scene: CARD_REWARD",
                "Goal: choose the best card reward for the deck, or SKIP if none fits.",
            ]
        )

        extra_lines: list[str] = []
        extra_lines.append("card_rewards:")
        extra_lines.append(_format_card_list(cards))
        extra_lines.append(
            f"skip_available: {_safe_str(screen_state.get('skip_available'))}"
        )

        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("")
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_combat_reward(
        self, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render prompt for COMBAT_REWARD scene."""
        scene_instructions = "\n".join(
            [
                "Scene: COMBAT_REWARD",
                "Goal: choose rewards (cards/relics/potions/gold) and proceed.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_event(self, state: dict[str, Any], knowledge: dict[str, Any]) -> str:
        """Render prompt for EVENT scene."""
        scene_instructions = "\n".join(
            [
                "Scene: EVENT",
                "Goal: choose the best event option based on risk/reward.",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_chest(self, state: dict[str, Any], knowledge: dict[str, Any]) -> str:
        """Render prompt for CHEST scene."""
        scene_instructions = "\n".join(
            [
                "Scene: CHEST",
                "Goal: open the chest and choose the best reward.",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_shop_room(
        self, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render prompt for SHOP_ROOM scene."""
        scene_instructions = "\n".join(
            [
                "Scene: SHOP_ROOM",
                "Goal: decide how to interact with the shop room (often transitions to SHOP_SCREEN).",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_rest(self, state: dict[str, Any], knowledge: dict[str, Any]) -> str:
        """Render prompt for REST (campfire) scene."""
        scene_instructions = "\n".join(
            [
                "Scene: REST",
                "Goal: choose the best campfire action.",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_boss_reward(
        self, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render prompt for BOSS_REWARD scene."""
        scene_instructions = "\n".join(
            [
                "Scene: BOSS_REWARD",
                "Goal: choose the best boss relic reward (usually exactly one).",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_grid(self, state: dict[str, Any], knowledge: dict[str, Any]) -> str:
        """Render prompt for GRID scene."""
        scene_instructions = "\n".join(
            [
                "Scene: GRID",
                "Goal: select from a grid of cards/options.",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_hand_select(
        self, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render prompt for HAND_SELECT scene."""
        scene_instructions = "\n".join(
            [
                "Scene: HAND_SELECT",
                "Goal: select card(s) from hand as required.",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_game_over(
        self, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render prompt for GAME_OVER scene."""
        scene_instructions = "\n".join(
            [
                "Scene: GAME_OVER",
                "Goal: finish/confirm and proceed.",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_complete(
        self, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render prompt for COMPLETE scene."""
        scene_instructions = "\n".join(
            [
                "Scene: COMPLETE",
                "Goal: proceed to the next state/screen.",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_none(self, state: dict[str, Any], knowledge: dict[str, Any]) -> str:
        """Render prompt for NONE scene."""
        scene_instructions = "\n".join(
            [
                "Scene: NONE",
                "Goal: wait or proceed until a real screen is available.",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)

    def _render_generic(
        self, state: dict[str, Any], knowledge: dict[str, Any]
    ) -> str:
        """Render prompt for unknown/unsupported scene types (fallback)."""
        scene_instructions = "\n".join(
            [
                "Scene: GENERIC",
                "Goal: choose the most appropriate next command for the current screen.",
                "Use available_commands and choice_list/screen_state if present.",
            ]
        )

        extra_lines: list[str] = []
        game_state = _safe_dict(state.get("game_state"))
        choice_list = _safe_list(game_state.get("choice_list"))
        if choice_list:
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        return self._build_prompt(scene_instructions, state, knowledge, extra_lines)


__all__ = ["PromptEngine"]
