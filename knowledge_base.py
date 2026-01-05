"""knowledge_base.py (v0.2)

Loads and serves static Slay the Spire domain knowledge from JSON files under `game_knowledge/`.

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

# Project-root anchored knowledge directory (do NOT rely on process cwd, since
# CommunicationMod may launch Python with a different working directory).
DEFAULT_KNOWLEDGE_DIR: Path = Path(__file__).resolve().parent / "game_knowledge"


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


def _render_kv(name: str, value: Any) -> str:
    """Render a single knowledge entry as compact text."""

    if value is None:
        return f"- {name}: (no data)"
    if isinstance(value, str):
        return f"- {name}: {value}"
    try:
        rendered = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
    except Exception:
        rendered = str(value)
    return f"- {name}: {rendered}"


@dataclass
class KnowledgeBase:
    """In-memory knowledge base loaded from `game_knowledge/` JSON files."""

    data_dir: Path = DEFAULT_KNOWLEDGE_DIR

    # Core knowledge maps (name -> description or structured value).
    cards: dict[str, Any] = field(default_factory=dict)
    relics: dict[str, Any] = field(default_factory=dict)
    powers: dict[str, Any] = field(default_factory=dict)
    potions: dict[str, Any] = field(default_factory=dict)

    # Enemy knowledge (name -> structured value), built from enemies/*.json
    enemies: dict[str, Any] = field(default_factory=dict)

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
        self.enemies.clear()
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

            # Enemies directory (structured; multiple schemas).
            if rel.parts and rel.parts[0].lower() == "enemies":
                try:
                    self._load_enemy_file(path)
                except Exception as e:
                    logger.warning("Failed to load enemy file %s: %s", rel, e)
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
        for required in (
            "cardlist.json",
            "reliclist.json",
            "powerlist.json",
            "potionlist.json",
        ):
            if not (self.data_dir / required).exists():
                logger.warning("Knowledge base missing expected file: %s", required)

        logger.info(
            "Knowledge base loaded: cards=%d relics=%d powers=%d potions=%d enemies=%d archetype_files=%d",
            len(self.cards),
            len(self.relics),
            len(self.powers),
            len(self.potions),
            len(self.enemies),
            len(self.archetypes),
        )

    def _load_flat_map_into(self, target: dict[str, Any], path: Path) -> None:
        data = _safe_load_json(path)
        if not isinstance(data, dict):
            raise TypeError(
                f"Expected JSON object at {path}, got {type(data).__name__}"
            )

        for k, v in data.items():
            if not isinstance(k, str):
                # Skip non-string keys (shouldn't happen in JSON, but be defensive).
                continue
            target[_norm_key(k)] = v

    def _load_archetype_file(self, path: Path) -> None:
        data = _safe_load_json(path)
        if not isinstance(data, dict):
            raise TypeError(
                f"Expected JSON object at {path}, got {type(data).__name__}"
            )

        # Store under stem (e.g. archetypes/ironclad.json -> "ironclad")
        file_key = _norm_key(path.stem)
        self.archetypes[file_key] = data

    def _load_enemy_file(self, path: Path) -> None:
        """Load enemy knowledge JSON under `enemies/` into `self.enemies`.

        Supported schemas (current repo):
        - monsters_non_boss.json: { "<EnemyName>": { ... "name": "<EnemyName>", ... } }
        - bosses.json: may contain a mix of:
          - { "<BossName>": { "name": "<BossName>", ... } }
          - { "<BossName>": { "<StageName>": { "name": "<StageName>", ... }, ... } }
        """
        data = _safe_load_json(path)
        if not isinstance(data, dict):
            raise TypeError(
                f"Expected JSON object at {path}, got {type(data).__name__}"
            )
        self._index_enemy_container(data, container_key=str(path.stem))

    def _index_enemy_container(self, obj: Any, *, container_key: str = "") -> None:
        """Index enemies by their 'name' field (best-effort)."""
        if not isinstance(obj, dict):
            return

        # If this object itself looks like an enemy entry, index it.
        maybe_name = obj.get("name")
        if isinstance(maybe_name, str) and maybe_name.strip():
            self.enemies[_norm_key(maybe_name)] = obj

        # Also index nested dictionaries.
        for k, v in obj.items():
            if not isinstance(k, str):
                continue
            if isinstance(v, dict):
                # If v looks like an enemy entry, index by v.name.
                v_name = v.get("name")
                if isinstance(v_name, str) and v_name.strip():
                    self.enemies[_norm_key(v_name)] = v
                # For boss containers (e.g. "Awakened One"), state name may match the top-level key.
                # If key isn't already indexed and v is a container of stages, index the key to the first
                # stage entry as a best-effort fallback.
                if _norm_key(k) not in self.enemies:
                    first_stage = None
                    for _, vv in v.items():
                        if isinstance(vv, dict):
                            nn = vv.get("name")
                            if isinstance(nn, str) and nn.strip():
                                first_stage = vv
                                break
                    if first_stage is not None:
                        self.enemies[_norm_key(k)] = first_stage

                # Recurse to pick up deeper nested entries if any.
                self._index_enemy_container(v, container_key=container_key)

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

    def query_enemy(self, name: str) -> dict[str, Any] | None:
        """Return enemy knowledge entry for a monster/boss by its display name."""
        got = self.enemies.get(_norm_key(name))
        return got if isinstance(got, dict) else None

    # --- Prompt helpers (v0.2 T3) ---

    def build_relevant_knowledge(
        self,
        *,
        character: str | None = None,
        cards: list[str] | None = None,
        powers: list[str] | None = None,
        relics: list[str] | None = None,
        potions: list[str] | None = None,
        max_items_per_category: int = 8,
    ) -> dict[str, Any]:
        """Build a compact knowledge payload for prompt filling.

        Returns:
            Dict with a single key `relevant_knowledge` (string), suitable to pass into
            `PromptEngine.render(..., knowledge=...)`.
        """

        lines: list[str] = []

        def take(xs: list[str] | None) -> list[str]:
            if not xs:
                return []
            return xs[: max(0, int(max_items_per_category))]

        picked_cards = take(cards)
        if picked_cards:
            lines.append("cards:")
            for name in picked_cards:
                lines.append(_render_kv(name, self.query_card(name)))

        picked_powers = take(powers)
        if picked_powers:
            lines.append("powers:")
            for name in picked_powers:
                lines.append(_render_kv(name, self.query_power(name)))

        picked_relics = take(relics)
        if picked_relics:
            lines.append("relics:")
            for name in picked_relics:
                lines.append(_render_kv(name, self.query_relic(name)))

        picked_potions = take(potions)
        if picked_potions:
            lines.append("potions:")
            for name in picked_potions:
                lines.append(_render_kv(name, self.query_potion(name)))

        return {"relevant_knowledge": "\n".join(lines).strip() if lines else ""}


__all__ = ["KnowledgeBase"]
