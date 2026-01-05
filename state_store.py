"""state_store.py

State storage module.

This module is intentionally simple in v0.1:
- `latest_state` is owned by the main (Tkinter) thread, so no extra synchronization.
- `extract_fields()` provides a small, stable mapping for UI consumption.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from state_fields import GameStateField, StateField


# Main-thread owned. Updated when consuming from state_queue.
_latest_state: dict[str, Any] | None = None


def update_state(state: dict[str, Any]) -> None:
    """Update the globally stored latest state.

    Args:
        state: Parsed state dict from CommunicationMod.
    """

    global _latest_state
    _latest_state = state


def get_state() -> dict[str, Any] | None:
    """Get a deepcopy of the globally stored latest state.

    Returning a deepcopy prevents external callers from mutating internal state
    by modifying the returned dict.
    """

    if _latest_state is None:
        return None
    return deepcopy(_latest_state)


def extract_fields(state: dict[str, Any]) -> dict[StateField, Any]:
    """Extract commonly used fields from a state dict.

    The UI layer can decide how to render missing/None values (e.g. UNKNOWN/N/A).

    Args:
        state: State dict.

    Returns:
        A flat dict containing common fields, keyed by `StateField`.
    """

    ready_for_command = state.get(StateField.READY_FOR_COMMAND.value)
    in_game = state.get(StateField.IN_GAME.value)
    available_commands = state.get(StateField.AVAILABLE_COMMANDS.value)
    error = state.get(StateField.ERROR.value)

    screen_type = None
    game_state = state.get(StateField.GAME_STATE.value)
    if isinstance(game_state, dict):
        screen_type = game_state.get(GameStateField.SCREEN_TYPE.value)

    return {
        StateField.READY_FOR_COMMAND: ready_for_command,
        StateField.IN_GAME: in_game,
        StateField.SCREEN_TYPE: screen_type,
        StateField.AVAILABLE_COMMANDS: available_commands,
        StateField.ERROR: error,
    }


def extract_prompt_entities(state: dict[str, Any]) -> dict[str, list[str] | str | None]:
    """Extract a small set of entity names from the state for knowledge lookup.

    This is intentionally best-effort and resilient to missing fields, because different
    `screen_type` payloads contain different shapes.

    Returns:
        Dict with keys like:
        - character: "IRONCLAD" / "THE_SILENT" ...
        - cards: list of card names (hand, rewards, etc.)
        - relics: list of relic names
        - potions: list of potion names
        - powers: list of power names (combat_state player + monsters, best-effort)
    """

    if not isinstance(state, dict):
        return {"character": None, "cards": [], "powers": [], "relics": [], "potions": []}

    game_state = state.get(StateField.GAME_STATE.value)
    if not isinstance(game_state, dict):
        return {"character": None, "cards": [], "powers": [], "relics": [], "potions": []}

    character = game_state.get("class")
    character_str = character if isinstance(character, str) else None

    # Cards may appear in multiple locations depending on screen_type.
    card_names: list[str] = []
    for key in ("hand", "deck", "discard_pile", "draw_pile"):
        maybe = game_state.get(key)
        if isinstance(maybe, list):
            for c in maybe:
                if isinstance(c, dict):
                    n = c.get("name")
                    if isinstance(n, str) and n.strip():
                        card_names.append(n.strip())

    screen_state = game_state.get("screen_state")
    if isinstance(screen_state, dict):
        # Card reward / grid / select screens often have `cards`.
        maybe_cards = screen_state.get("cards")
        if isinstance(maybe_cards, list):
            for c in maybe_cards:
                if isinstance(c, dict):
                    n = c.get("name")
                    if isinstance(n, str) and n.strip():
                        card_names.append(n.strip())

    relic_names: list[str] = []
    relics = game_state.get("relics")
    if isinstance(relics, list):
        for r in relics:
            if isinstance(r, dict):
                n = r.get("name")
                if isinstance(n, str) and n.strip():
                    relic_names.append(n.strip())

    potion_names: list[str] = []
    potions = game_state.get("potions")
    if isinstance(potions, list):
        for p in potions:
            if isinstance(p, dict):
                # CommunicationMod represents empty potion slots with id="Potion Slot"
                # (name is localized, e.g. "Potion Slot" / "药水栏"). We must exclude those.
                pid = p.get("id")
                if isinstance(pid, str) and pid.strip().lower() == "potion slot":
                    continue

                n = p.get("name")
                if not isinstance(n, str) or not n.strip():
                    continue

                # Backward/locale compatibility fallback: some logs/states may only provide name.
                normalized_name = n.strip().lower()
                if normalized_name in ("potion slot", "药水栏"):
                    continue

                potion_names.append(n.strip())

    # Powers (best-effort): available primarily in combat_state.
    power_names: list[str] = []
    combat_state = game_state.get("combat_state")
    if isinstance(combat_state, dict):
        player = combat_state.get("player")
        if isinstance(player, dict):
            maybe_powers = player.get("powers")
            if isinstance(maybe_powers, list):
                for p in maybe_powers:
                    if isinstance(p, dict):
                        n = p.get("name")
                        if isinstance(n, str) and n.strip():
                            power_names.append(n.strip())

        monsters = combat_state.get("monsters")
        if isinstance(monsters, list):
            for m in monsters:
                if not isinstance(m, dict):
                    continue
                maybe_powers = m.get("powers")
                if isinstance(maybe_powers, list):
                    for p in maybe_powers:
                        if isinstance(p, dict):
                            n = p.get("name")
                            if isinstance(n, str) and n.strip():
                                power_names.append(n.strip())

    # Deduplicate while preserving order.
    def _dedup(seq: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for x in seq:
            key = x.strip().lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(x)
        return out

    return {
        "character": character_str,
        "cards": _dedup(card_names),
        "powers": _dedup(power_names),
        "relics": _dedup(relic_names),
        "potions": _dedup(potion_names),
    }
