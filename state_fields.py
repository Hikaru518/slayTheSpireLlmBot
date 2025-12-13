"""state_fields.py

Centralized field keys for CommunicationMod state JSON.

"""

from __future__ import annotations

from enum import Enum


class StateField(str, Enum):
    # top-level keys
    READY_FOR_COMMAND = "ready_for_command"
    IN_GAME = "in_game"
    AVAILABLE_COMMANDS = "available_commands"
    ERROR = "error"
    GAME_STATE = "game_state"

    # flattened/derived keys (for UI projections)
    SCREEN_TYPE = "screen_type"


class GameStateField(str, Enum):
    SCREEN_TYPE = "screen_type"
