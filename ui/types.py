"""UI-level types and enums.

This module centralizes enums used by the UI layer (not protocol fields).
"""

from __future__ import annotations

from enum import Enum
from typing import Any, TypeAlias, TypedDict


class StatusField(str, Enum):
    CONNECTION = "connection"
    HANDSHAKE = "handshake"
    READY_FOR_COMMAND = "ready_for_command"
    IN_GAME = "in_game"
    SCREEN_TYPE = "screen_type"
    LAST_STATE_TS = "last_state_ts"
    ERROR = "error"


class ConnectionStatus(str, Enum):
    UNKNOWN = "UNKNOWN"
    DISCONNECTED = "DISCONNECTED"
    CONNECTED = "CONNECTED"


class HandshakeStatus(str, Enum):
    UNKNOWN = "UNKNOWN"
    READY_SENT = "READY_SENT"


class StatusBarData(TypedDict, total=False):
    """
    Data model for the top status bar (T7).

    This describes the *raw* values before UI rendering. The UI will render them via:
    - None -> "N/A"
    - bool -> "TRUE"/"FALSE"
    - list/dict -> compact JSON string
    - other -> str(value)

    Expected sources:
    - connection/handshake/last_state_ts: UI-owned (set by run_gui.py)
    - ready_for_command/in_game/screen_type/error: derived from CommunicationMod state JSON
      via state_store.extract_fields()
    """

    connection: ConnectionStatus
    handshake: HandshakeStatus
    ready_for_command: bool | None
    in_game: bool | None
    screen_type: str | None
    last_state_ts: str | None
    error: Any | None


RenderedStatusBarData: TypeAlias = dict[StatusField, str]


__all__ = [
    "ConnectionStatus",
    "HandshakeStatus",
    "RenderedStatusBarData",
    "StatusBarData",
    "StatusField",
]
