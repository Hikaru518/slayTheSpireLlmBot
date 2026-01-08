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

def _safe_list(v: Any) -> list[Any]:
    return v if isinstance(v, list) else []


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


def _parse_play_card_meta(action: Any, state: dict[str, Any]) -> dict[str, Any] | None:
    """Best-effort parse PLAY <CardIndex> or PLAY_UUID <uuid> and resolve to {index,name,uuid}.

    Notes:
    - CardIndex is 1-based in this project's command spec; special case: 0 means the 10th card.
    - We resolve the card against the *current state's* combat_state.hand at the moment we append.
    """
    if not isinstance(action, str):
        return None
    parts = action.strip().split()
    if len(parts) < 2:
        return None
    verb = parts[0].strip().lower()

    gs = _safe_dict(state.get("game_state"))
    cs = _safe_dict(gs.get("combat_state"))
    hand = _safe_list(cs.get("hand"))

    if verb == "play":
        try:
            raw_idx = int(parts[1])
        except Exception:
            return None
        # Spec: 0 means 10th card.
        idx = 10 if raw_idx == 0 else raw_idx
        if idx <= 0:
            return None
        if len(hand) < idx:
            return None
        card = hand[idx - 1]
        if not isinstance(card, dict):
            return None
        name = card.get("name")
        uuid = card.get("uuid")
        if not isinstance(name, str) or not name.strip():
            return None
        if not isinstance(uuid, str) or not uuid.strip():
            return None
        return {"index": idx, "name": name.strip(), "uuid": uuid.strip()}

    if verb == "play_uuid":
        cu = parts[1].strip()
        if not cu:
            return None
        for i, c in enumerate(hand):
            if not isinstance(c, dict):
                continue
            uuid = c.get("uuid")
            if isinstance(uuid, str) and uuid.strip() == cu:
                name = c.get("name")
                if not isinstance(name, str) or not name.strip():
                    return None
                return {"index": i + 1, "name": name.strip(), "uuid": cu}
        return None

    return None


@dataclass
class TurnHistoryBuffer:
    """A per-turn rolling buffer of {action, action_summary, reason, card?} entries."""

    max_entries: int = 5
    _turn: int | None = None
    _entries: deque[dict[str, Any]] = field(default_factory=deque)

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

    def append(self, action: Any, reason: Any, action_summary: Any = "") -> None:
        a = str(action).strip() if action is not None else ""
        s = str(action_summary).strip() if action_summary is not None else ""
        r = str(reason).strip() if reason is not None else ""
        self._entries.append({"action": a, "action_summary": s, "reason": r})
        while len(self._entries) > int(self.max_entries):
            self._entries.popleft()

    def append_suggestion(
        self, action: Any, reason: Any, action_summary: Any, state: dict[str, Any]
    ) -> None:
        """Append an LLM suggestion entry, enriching PLAY with card name+uuid."""
        a = str(action).strip() if action is not None else ""
        s = str(action_summary).strip() if action_summary is not None else ""
        r = str(reason).strip() if reason is not None else ""
        entry: dict[str, Any] = {"action": a, "action_summary": s, "reason": r}
        meta = _parse_play_card_meta(a, state)
        if meta is not None:
            entry["card"] = meta
        self._entries.append(entry)
        while len(self._entries) > int(self.max_entries):
            self._entries.popleft()

    def to_list(self) -> list[dict[str, Any]]:
        return list(self._entries)


