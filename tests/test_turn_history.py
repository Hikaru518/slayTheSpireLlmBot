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

    def test_append_suggestion_enriches_play_with_card_meta(self) -> None:
        buf = TurnHistoryBuffer(max_entries=5)
        state = {
            "game_state": {
                "combat_state": {
                    "turn": 1,
                    "hand": [
                        {"name": "Strike", "uuid": "u1"},
                        {"name": "Bash", "uuid": "u2"},
                    ],
                }
            }
        }
        buf.reset_if_turn_changed(state)
        buf.append_suggestion("PLAY 2", "do bash", "Played Bash.", state)
        out = buf.to_list()
        assert len(out) == 1
        assert out[0]["action"] == "PLAY 2"
        assert out[0]["reason"] == "do bash"
        assert out[0]["card"] == {"index": 2, "name": "Bash", "uuid": "u2"}

    def test_append_suggestion_non_play_has_no_card_meta(self) -> None:
        buf = TurnHistoryBuffer(max_entries=5)
        state = {"game_state": {"combat_state": {"turn": 1, "hand": []}}}
        buf.reset_if_turn_changed(state)
        buf.append_suggestion("END", "end turn", "Ended turn.", state)
        out = buf.to_list()
        assert len(out) == 1
        assert out[0]["action"] == "END"
        assert "card" not in out[0]


