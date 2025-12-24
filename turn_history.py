"""turn_history.py

Small utility to keep a per-turn rolling history for prompts.

Current usage:
- COMBAT scene: keep the last N LLM suggestions within the same turn.
- When the turn changes, the history is cleared.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any


def _safe_dict(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _extract_turn_number(state: dict[str, Any]) -> int | None:
    """Best-effort turn extraction.

We support both:
- `state["game_state"]["turn"]`
- `state["game_state"]["combat_state"]["turn"]`

Some CommunicationMod payloads/logs differ; this keeps behavior robust.
    """

    gs = _safe_dict(state.get("game_state"))

    turn = gs.get("turn")
    if isinstance(turn, int):
        return turn

    cs = _safe_dict(gs.get("combat_state"))
    turn = cs.get("turn")
    if isinstance(turn, int):
        return turn

    return None


@dataclass
class TurnHistoryBuffer:
    """A per-turn rolling buffer of {action, reason} entries."""

    max_entries: int = 5
    _turn: int | None = None
    _entries: deque[dict[str, str]] = field(default_factory=deque)

    def reset_if_turn_changed(self, state: dict[str, Any]) -> None:
        new_turn = _extract_turn_number(state)

        # If we can't extract a turn, be conservative and clear.
        if new_turn is None:
            self._turn = None
            self._entries.clear()
            return

        if self._turn is None or new_turn != self._turn:
            self._turn = new_turn
            self._entries.clear()

    def append(self, action: Any, reason: Any) -> None:
        a = str(action).strip() if action is not None else ""
        r = str(reason).strip() if reason is not None else ""
        self._entries.append({"action": a, "reason": r})
        while len(self._entries) > int(self.max_entries):
            self._entries.popleft()

    def to_list(self) -> list[dict[str, str]]:
        return list(self._entries)


