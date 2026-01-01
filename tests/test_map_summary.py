from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from map_summary import build_map_summary


def test_build_map_summary_from_example_state() -> None:
    p = Path(__file__).parent.parent / "debug" / "state_example_MAP.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    game_state = doc.get("game_state", {})

    out = build_map_summary(game_state)
    assert "map_summary" in out
    ms = out["map_summary"]
    assert isinstance(ms, dict)

    assert "choices" in ms
    assert "global_warnings" in ms
    assert isinstance(ms["choices"], dict)
    assert isinstance(ms["global_warnings"], list)

    choice_list = [str(c) for c in game_state.get("choice_list", [])]
    assert set(ms["choices"].keys()) == set(choice_list)

    for c in choice_list:
        entry = ms["choices"][c]
        assert "start_node" in entry
        assert "paths_to_next_checkpoint" in entry
        assert "nearest_specials" in entry
        assert "to_boss_max_counts" in entry
        assert "warnings" in entry

        pt = entry["paths_to_next_checkpoint"]
        assert isinstance(pt, list)
        # Each path should be a list of {x,y,symbol}.
        for path in pt:
            assert isinstance(path, list)
            for node in path:
                assert isinstance(node, dict)
                assert set(node.keys()) >= {"x", "y", "symbol"}

        assert isinstance(entry["nearest_specials"], dict)
        assert isinstance(entry["to_boss_max_counts"], dict)
        assert isinstance(entry["warnings"], list)

