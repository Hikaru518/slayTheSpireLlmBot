"""Test state_store module functionality

Test coverage:
1. update_state() updates latest_state
2. get_state() returns latest_state
3. extract_fields() extracts common top-level and nested fields
4. extract_fields() handles missing fields without crashing
5. extract_fields() handles non-dict game_state gracefully
6. extract_prompt_entities() filters empty potion slots (Potion Slot / localized names)
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from _pytest.fixtures import FixtureRequest

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))
import state_store
from state_fields import StateField


class TestStateStore:
    """Test state_store module"""

    @pytest.fixture(autouse=True)
    def _reload_module(self) -> None:
        """Ensure tests are isolated (module-level global).

        We reload the module so that its module-level state is re-initialized.
        Concretely, this resets the internal `_latest_state` back to None.
        """

        importlib.reload(state_store)

    def test_update_and_get_state(self) -> None:
        """Test 1-2: update_state() and get_state()"""

        state: dict[str, Any] = {"ready_for_command": True}
        assert state_store.get_state() is None

        state_store.update_state(state)
        got = state_store.get_state()
        assert got == state
        assert got is not state  # get_state returns a deepcopy

    def test_extract_fields_full_state(self) -> None:
        """Test 3: extract_fields() extracts common fields."""

        state: dict[str, Any] = {
            "ready_for_command": False,
            "in_game": True,
            "available_commands": ["PLAY", "END"],
            "error": None,
            "game_state": {"screen_type": "COMBAT"},
        }

        extracted = state_store.extract_fields(state)
        assert extracted == {
            StateField.READY_FOR_COMMAND: False,
            StateField.IN_GAME: True,
            StateField.SCREEN_TYPE: "COMBAT",
            StateField.AVAILABLE_COMMANDS: ["PLAY", "END"],
            StateField.ERROR: None,
        }

    def test_extract_fields_missing_fields(self) -> None:
        """Test 4: extract_fields() handles missing fields."""

        state: dict[str, Any] = {}
        extracted = state_store.extract_fields(state)

        assert extracted == {
            StateField.READY_FOR_COMMAND: None,
            StateField.IN_GAME: None,
            StateField.SCREEN_TYPE: None,
            StateField.AVAILABLE_COMMANDS: None,
            StateField.ERROR: None,
        }

    def test_extract_fields_non_dict_game_state(self) -> None:
        """Test 5: extract_fields() handles non-dict game_state."""

        state: dict[str, Any] = {"game_state": "not-a-dict"}
        extracted = state_store.extract_fields(state)
        assert extracted[StateField.SCREEN_TYPE] is None

    def test_extract_prompt_entities_filters_empty_potion_slots(self) -> None:
        """Test 6: extract_prompt_entities() excludes empty potion slots."""

        state: dict[str, Any] = {
            "game_state": {
                "potions": [
                    {"id": "Potion Slot", "name": "Potion Slot"},
                    {"id": "Explosive Potion", "name": "Explosive Potion"},
                ]
            }
        }

        entities = state_store.extract_prompt_entities(state)
        assert entities["potions"] == ["Explosive Potion"]

    def test_extract_prompt_entities_extracts_powers(self) -> None:
        """Test 7: extract_prompt_entities() extracts/dedups powers from combat_state."""
        state: dict[str, Any] = {
            "game_state": {
                "combat_state": {
                    "player": {"powers": [{"name": "Strength"}, {"name": "Strength"}]},
                    "monsters": [
                        {"powers": [{"name": "Artifact"}]},
                        {"powers": [{"name": "Artifact"}, {"name": "Vulnerable"}]},
                    ],
                }
            }
        }
        entities = state_store.extract_prompt_entities(state)
        assert entities["powers"] == ["Strength", "Artifact", "Vulnerable"]
