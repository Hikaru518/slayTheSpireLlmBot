"""knowledge_base.py (v0.2)

Loads and serves static Slay the Spire domain knowledge from JSON files under `data/`.

Design goals (v0.2 T1):
- Load all JSON files at startup (non-fatal per-file errors).
- Build in-memory indexes for fast lookup.
- Provide simple query_* APIs for cards/relics/powers/potions/archetypes.

Important:
- Lookup is **name-only** (per user decision). Keys are normalized with `strip().lower()`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
from typing import Any


logger = logging.getLogger(__name__)


def _norm_key(name: str) -> str:
    return name.strip().lower()


def _is_processors_path(path: Path) -> bool:
    # Skip optional processors scripts directory if present; those may also include JSON.
    # We only want domain knowledge files.
    parts = {p.lower() for p in path.parts}
    return "processors" in parts


def _safe_load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


@dataclass
class KnowledgeBase:
    """In-memory knowledge base loaded from `data/` JSON files."""

    data_dir: Path = Path("data")

    # Core knowledge maps (name -> description or structured value).
    cards: dict[str, Any] = field(default_factory=dict)
    relics: dict[str, Any] = field(default_factory=dict)
    powers: dict[str, Any] = field(default_factory=dict)
    potions: dict[str, Any] = field(default_factory=dict)

    # Archetypes are structured: file-stem -> dict of archetype_id -> details dict.
    archetypes: dict[str, dict[str, Any]] = field(default_factory=dict)

    def load_all(self) -> None:
        """Load all knowledge JSON files under `data_dir` into memory.

        - Walks `data_dir` recursively.
        - Loads known root files into dedicated indexes:
          cardlist.json / reliclist.json / powerlist.json / potionlist.json
        - Loads JSON files under `data_dir/archetypes/` into `self.archetypes`.
        - Per-file load failure logs a warning and continues.
        """

        # Reset on reload
        self.cards.clear()
        self.relics.clear()
        self.powers.clear()
        self.potions.clear()
        self.archetypes.clear()

        if not self.data_dir.exists():
            logger.warning("Knowledge base data dir missing: %s", self.data_dir)
            return

        known_root_files = {
            "cardlist.json": ("cards", self._load_flat_map_into),
            "reliclist.json": ("relics", self._load_flat_map_into),
            "powerlist.json": ("powers", self._load_flat_map_into),
            "potionlist.json": ("potions", self._load_flat_map_into),
        }

        # Walk all json files.
        for path in self.data_dir.rglob("*.json"):
            if _is_processors_path(path):
                continue

            try:
                rel = path.relative_to(self.data_dir)
            except Exception:
                rel = path

            # Root known files.
            if path.parent == self.data_dir and path.name in known_root_files:
                target_name, loader = known_root_files[path.name]
                try:
                    loader(getattr(self, target_name), path)
                except Exception as e:
                    logger.warning("Failed to load %s: %s", rel, e)
                continue

            # Archetypes directory (structured).
            if rel.parts and rel.parts[0].lower() == "archetypes":
                try:
                    self._load_archetype_file(path)
                except Exception as e:
                    logger.warning("Failed to load archetype file %s: %s", rel, e)
                continue

            # Unknown json file:
            # v0.2 doc says "load all JSON files" and per-file failures should be non-fatal.
            # We don't store unknown categories yet, but we *do* attempt to parse them so that:
            # - invalid JSON gets surfaced as a warning
            # - future extensions can reuse this walk without changing failure semantics
            try:
                _safe_load_json(path)
            except Exception as e:
                logger.warning("Failed to load %s: %s", rel, e)

        # Warn on missing key files (helps manual acceptance testing).
        for required in ("cardlist.json", "reliclist.json", "powerlist.json", "potionlist.json"):
            if not (self.data_dir / required).exists():
                logger.warning("Knowledge base missing expected file: %s", required)

        logger.info(
            "Knowledge base loaded: cards=%d relics=%d powers=%d potions=%d archetype_files=%d",
            len(self.cards),
            len(self.relics),
            len(self.powers),
            len(self.potions),
            len(self.archetypes),
        )

    def _load_flat_map_into(self, target: dict[str, Any], path: Path) -> None:
        data = _safe_load_json(path)
        if not isinstance(data, dict):
            raise TypeError(f"Expected JSON object at {path}, got {type(data).__name__}")

        for k, v in data.items():
            if not isinstance(k, str):
                # Skip non-string keys (shouldn't happen in JSON, but be defensive).
                continue
            target[_norm_key(k)] = v

    def _load_archetype_file(self, path: Path) -> None:
        data = _safe_load_json(path)
        if not isinstance(data, dict):
            raise TypeError(f"Expected JSON object at {path}, got {type(data).__name__}")

        # Store under stem (e.g. archetypes/ironclad.json -> "ironclad")
        file_key = _norm_key(path.stem)
        self.archetypes[file_key] = data

    # --- Query APIs (name-only) ---

    def query_card(self, name: str) -> Any | None:
        return self.cards.get(_norm_key(name))

    def query_relic(self, name: str) -> Any | None:
        return self.relics.get(_norm_key(name))

    def query_power(self, name: str) -> Any | None:
        return self.powers.get(_norm_key(name))

    def query_potion(self, name: str) -> Any | None:
        return self.potions.get(_norm_key(name))

    def query_archetype(self, character: str) -> dict[str, Any] | None:
        """Return archetype knowledge for a character (e.g. 'ironclad')."""

        got = self.archetypes.get(_norm_key(character))
        if got is None or not isinstance(got, dict):
            return None
        return got


__all__ = ["KnowledgeBase"]


