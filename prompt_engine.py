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

from dataclasses import dataclass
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


@dataclass(frozen=True)
class PromptTemplate:
    """A hard-coded prompt template for a screen_type."""

    screen_type: str
    static_instructions: str
    scene_instructions: str


class PromptEngine:
    """Prompt renderer for CommunicationMod screen types."""

    def __init__(self) -> None:
        self._templates: dict[str, PromptTemplate] = self._build_templates()

    def _build_templates(self) -> dict[str, PromptTemplate]:
        # Static instruction block (KV-cache friendly): shared across scenes.
        static = "\n".join(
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

        def t(screen_type: str, scene_instructions: str) -> PromptTemplate:
            return PromptTemplate(
                screen_type=screen_type,
                static_instructions=static,
                scene_instructions=scene_instructions.strip(),
            )

        def placeholder(screen_type: str, goal: str) -> PromptTemplate:
            """Create a placeholder template for a known screen_type we haven't specialized yet."""

            return t(
                screen_type,
                "\n".join(
                    [
                        f"Scene: {screen_type}",
                        f"Goal: {goal}",
                        "Use available_commands and choice_list/screen_state if present.",
                    ]
                ),
            )

        return {
            "COMBAT": t(
                "COMBAT",
                "\n".join(
                    [
                        "Scene: COMBAT",
                        "Goal: win the fight while preserving HP and resources.",
                        "If PLAY is available, you may play a card by index/target per available command spec.",
                        "If END is available and no better play exists, end the turn.",
                    ]
                ),
            ),
            "MAP": t(
                "MAP",
                "\n".join(
                    [
                        "Scene: MAP",
                        "Goal: choose the next node/path.",
                        "Use choice_list / map nodes info if present.",
                    ]
                ),
            ),
            "SHOP_SCREEN": t(
                "SHOP_SCREEN",
                "\n".join(
                    [
                        "Scene: SHOP_SCREEN",
                        "Goal: buy strong items/cards/relics within gold constraints, or leave.",
                        "Be mindful of potion slots and remove-card costs if present.",
                    ]
                ),
            ),
            "CARD_REWARD": t(
                "CARD_REWARD",
                "\n".join(
                    [
                        "Scene: CARD_REWARD",
                        "Goal: choose the best card reward for the deck, or SKIP if none fits.",
                    ]
                ),
            ),
            # ---- Known CommunicationMod screen types (placeholders for v0.2) ----
            # These entries exist so every known `screen_type` maps to an explicit scene template,
            # even if we haven't implemented deeper scene-specific rendering logic yet.
            "EVENT": placeholder(
                "EVENT", "choose the best event option based on risk/reward"
            ),
            "CHEST": placeholder("CHEST", "open the chest and choose the best reward"),
            "SHOP_ROOM": placeholder(
                "SHOP_ROOM",
                "decide how to interact with the shop room (often transitions to SHOP_SCREEN)",
            ),
            "REST": placeholder("REST", "choose the best campfire action"),
            "COMBAT_REWARD": placeholder(
                "COMBAT_REWARD",
                "choose rewards (cards/relics/potions/gold) and proceed",
            ),
            "BOSS_REWARD": placeholder(
                "BOSS_REWARD",
                "choose the best boss relic reward (usually exactly one)",
            ),
            "GRID": placeholder("GRID", "select from a grid of cards/options"),
            "HAND_SELECT": placeholder(
                "HAND_SELECT", "select card(s) from hand as required"
            ),
            "GAME_OVER": placeholder("GAME_OVER", "finish/confirm and proceed"),
            "COMPLETE": placeholder("COMPLETE", "proceed to the next state/screen"),
            "NONE": placeholder(
                "NONE", "wait or proceed until a real screen is available"
            ),
            "GENERIC": t(
                "GENERIC",
                "\n".join(
                    [
                        "Scene: GENERIC",
                        "Goal: choose the most appropriate next command for the current screen.",
                    ]
                ),
            ),
            # UNKNOWN is a defensive fallback for missing/invalid scene_type inputs.
            "UNKNOWN": placeholder(
                "UNKNOWN",
                "wait safely and rely on available_commands / next state update",
            ),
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
        tpl = self._templates.get(st) or self._templates["GENERIC"]

        # --- Dynamic context (NOT cache-friendly) ---
        state_block = self._render_state_block(st, state)
        knowledge_block = self._render_knowledge_block(knowledge)

        return (
            "\n\n".join(
                [
                    tpl.static_instructions,
                    tpl.scene_instructions,
                    "=== DYNAMIC CONTEXT (NOT cache-friendly) ===",
                    state_block,
                    knowledge_block,
                ]
            ).strip()
            + "\n"
        )

    def _render_state_block(self, screen_type: str, state: dict[str, Any]) -> str:
        state = _safe_dict(state)
        game_state = _safe_dict(state.get("game_state"))
        screen_state = _safe_dict(game_state.get("screen_state"))

        available_commands = _safe_list(state.get("available_commands"))
        choice_list = _safe_list(game_state.get("choice_list"))

        header = "\n".join(
            [
                f"screen_type: {screen_type}",
                f"ready_for_command: {_safe_str(state.get('ready_for_command'))}",
                f"in_game: {_safe_str(state.get('in_game'))}",
                f"available_commands: {', '.join(str(x) for x in available_commands) if available_commands else 'N/A'}",
                "",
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

        # Scene-specific details (best-effort; missing fields are fine).
        extra_lines: list[str] = []

        if choice_list:
            extra_lines.append("")
            extra_lines.append("choice_list:")
            extra_lines.extend(
                [f"- [{i}] {_safe_str(x)}" for i, x in enumerate(choice_list)]
            )

        # CARD_REWARD: cards live under game_state.screen_state.cards.
        if screen_type == "CARD_REWARD":
            cards = _safe_list(screen_state.get("cards"))
            extra_lines.append("")
            extra_lines.append("card_rewards:")
            extra_lines.append(_format_card_list(cards))
            extra_lines.append(
                f"skip_available: {_safe_str(screen_state.get('skip_available'))}"
            )

        # MAP: some states contain a map node list (varies by mod version).
        if screen_type == "MAP":
            nodes = _safe_list(game_state.get("map"))
            if nodes:
                extra_lines.append("")
                extra_lines.append("map_nodes (raw json):")
                extra_lines.append(_as_json(nodes)[:4000])

        # COMBAT: try to render combat_state if present (shape may vary).
        if screen_type == "COMBAT":
            combat_state = game_state.get("combat_state")
            if combat_state is not None:
                extra_lines.append("")
                extra_lines.append("combat_state (raw json):")
                extra_lines.append(_as_json(combat_state)[:4000])

        return (header + "\n" + "\n".join(extra_lines)).strip()

    def _render_knowledge_block(self, knowledge: dict[str, Any]) -> str:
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


__all__ = ["PromptEngine", "PromptTemplate"]
