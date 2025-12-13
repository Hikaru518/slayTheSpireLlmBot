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
