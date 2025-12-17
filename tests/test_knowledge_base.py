"""Tests for knowledge_base (v0.2 T1)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))
from knowledge_base import KnowledgeBase


class TestKnowledgeBase:
    def test_load_all_and_query_name_only(self, tmp_path: Path) -> None:
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        (data_dir / "cardlist.json").write_text(
            json.dumps({"Strike": "Deal 6 damage.", "Bash": "Deal 8 damage."}),
            encoding="utf-8",
        )
        (data_dir / "reliclist.json").write_text(
            json.dumps({"Burning Blood": "Heal 6 HP."}),
            encoding="utf-8",
        )
        (data_dir / "powerlist.json").write_text(
            json.dumps({"Strength": "Attack +X."}),
            encoding="utf-8",
        )
        (data_dir / "potionlist.json").write_text(
            json.dumps({"Fire Potion": "Deal 20 damage."}),
            encoding="utf-8",
        )

        archetypes = data_dir / "archetypes"
        archetypes.mkdir()
        (archetypes / "ironclad.json").write_text(
            json.dumps({"strength_stack": {"description": "..."}}),
            encoding="utf-8",
        )

        kb = KnowledgeBase(data_dir=data_dir)
        kb.load_all()

        # Name-only lookup (case-insensitive)
        assert kb.query_card("Strike") == "Deal 6 damage."
        assert kb.query_card(" strike ") == "Deal 6 damage."
        assert kb.query_relic("burning blood") == "Heal 6 HP."
        assert kb.query_power("Strength") == "Attack +X."
        assert kb.query_potion("Fire Potion") == "Deal 20 damage."

        got_arch = kb.query_archetype("IRONCLAD")
        assert isinstance(got_arch, dict)
        assert "strength_stack" in got_arch

        # No id fallback
        assert kb.query_card("Strike_R") is None

    def test_bad_json_does_not_break_other_files(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        data_dir = tmp_path / "data"
        data_dir.mkdir()

        (data_dir / "cardlist.json").write_text(
            json.dumps({"Strike": "Deal 6 damage."}),
            encoding="utf-8",
        )
        (data_dir / "bad.json").write_text("{not valid json", encoding="utf-8")

        kb = KnowledgeBase(data_dir=data_dir)

        with caplog.at_level("WARNING"):
            kb.load_all()

        # Still loads valid known file
        assert kb.query_card("Strike") == "Deal 6 damage."

        # And logs a warning about failure (message content may vary; just check "Failed to load")
        assert any("Failed to load" in rec.message for rec in caplog.records)


