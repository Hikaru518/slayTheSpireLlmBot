"""
Test turn_history module functionality.
"""

from __future__ import annotations

from pathlib import Path
import sys

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))

from turn_history import TurnHistoryBuffer


class TestTurnHistoryBuffer:
    def test_keeps_last_5(self) -> None:
        buf = TurnHistoryBuffer(max_entries=5)
        state = {"game_state": {"turn": 1}}
        buf.reset_if_turn_changed(state)
        for i in range(7):
            buf.append(f"A{i}", f"R{i}")
        out = buf.to_list()
        assert len(out) == 5
        assert out[0]["action"] == "A2"
        assert out[-1]["action"] == "A6"

    def test_turn_change_clears_game_state_turn(self) -> None:
        buf = TurnHistoryBuffer(max_entries=5)
        s1 = {"game_state": {"turn": 1}}
        s2 = {"game_state": {"turn": 2}}
        buf.reset_if_turn_changed(s1)
        buf.append("PLAY 1", "x")
        assert len(buf.to_list()) == 1
        buf.reset_if_turn_changed(s2)
        assert buf.to_list() == []

    def test_turn_change_clears_combat_state_turn(self) -> None:
        buf = TurnHistoryBuffer(max_entries=5)
        s1 = {"game_state": {"combat_state": {"turn": 1}}}
        s2 = {"game_state": {"combat_state": {"turn": 2}}}
        buf.reset_if_turn_changed(s1)
        buf.append("PLAY 1", "x")
        assert len(buf.to_list()) == 1
        buf.reset_if_turn_changed(s2)
        assert buf.to_list() == []


