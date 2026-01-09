"""suggestion_generator.py (v0.2 T4)

Coordinates the full suggestion generation pipeline:
- trigger-condition checks based on CommunicationMod state
- prompt rendering (PromptEngine)
- async LLM call (LLMClient) using a single-worker ThreadPoolExecutor
- cancellation when newer state arrives

This module must not print to stdout (stdout is protocol-only).
"""

from __future__ import annotations

from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
import json
import logging
import threading
import time
from typing import Any, Callable, Optional
import uuid

from knowledge_base import KnowledgeBase
from config import LLMRoutingConfig
from llm_client import create_llm_client, extract_first_json_object, strip_code_fences
from map_summary import build_map_summary
from state_store import extract_prompt_entities
from turn_history import TurnHistoryBuffer
from transport import send_command


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SuggestionResultV04:
    """v0.4 parsed suggestion result (strict JSON).

    Schema (strict):
      {"action": <ACTION_OBJECT>, "action_summary": "<string>", "reason": "<string>", "plan": "<string>"}

    Notes:
    - `errors` is internal but used for UI gating and traceability.
    - When `errors` is non-empty, callers must not auto-execute commands.
    """

    action: dict[str, Any]
    action_summary: str
    reason: str
    plan: str
    errors: list[str]
    # Optional memory payload returned by LLM (e.g. {"deck_summary": "..."}).
    memory: dict[str, Any] | None = None
    # Trace plan_id for this generation (best-effort; used by UI/autorun diagnostics).
    plan_id: str | None = None
    format: str = "action_plan_v0_5_obj"


@dataclass
class RewardFlowHistoryBuffer:
    """Rolling history for the reward-flow (COMBAT_REWARD <-> CARD_REWARD).

    Stores recent LLM suggestions as {action, reason} pairs.

    Reset rules:
    - Clear when leaving reward screens (scene_type not in {COMBAT_REWARD, CARD_REWARD})
    - Clear when floor changes (best-effort) to avoid cross-floor leakage
    """

    max_entries: int = 5
    _floor: int | None = None
    _entries: deque[dict[str, Any]] = field(default_factory=deque)

    def reset_if_needed(self, *, scene_type: str, state: dict[str, Any]) -> None:
        st = str(scene_type or "").strip().upper()
        if st not in ("COMBAT_REWARD", "CARD_REWARD"):
            self._floor = None
            self._entries.clear()
            return

        gs = _safe_dict(state.get("game_state"))
        floor = gs.get("floor")
        if isinstance(floor, int):
            if self._floor is None:
                self._floor = floor
            elif floor != self._floor:
                self._floor = floor
                self._entries.clear()

    def append_suggestion(self, action: Any, reason: Any) -> None:
        a = str(action).strip() if action is not None else ""
        r = str(reason).strip() if reason is not None else ""
        if not a and not r:
            return
        self._entries.append({"action": a, "reason": r})
        while len(self._entries) > int(self.max_entries):
            self._entries.popleft()

    def to_list(self) -> list[dict[str, Any]]:
        return list(self._entries)


@dataclass
class ShopFlowHistoryBuffer:
    """Rolling history for shop-flow (SHOP_ROOM <-> SHOP_SCREEN).

    Stores recent LLM suggestions as {scene, actions, reason}.

    Reset rules:
    - Clear when leaving shop screens (scene_type not in {SHOP_ROOM, SHOP_SCREEN})
    - Clear when floor changes (best-effort) to avoid cross-floor leakage
    """

    max_entries: int = 5
    _floor: int | None = None
    _entries: deque[dict[str, Any]] = field(default_factory=deque)

    def reset_if_needed(self, *, scene_type: str, state: dict[str, Any]) -> None:
        st = str(scene_type or "").strip().upper()
        gs = _safe_dict(state.get("game_state"))
        # In CommunicationMod, shop-related sub-screens (e.g. GRID for purge) can still be in
        # room_type="ShopRoom". We treat that as still inside the shop flow.
        room_type = str(gs.get("room_type", "")).strip().lower()
        in_shop_room = room_type == "shoproom"

        if (not in_shop_room) and (st not in ("SHOP_ROOM", "SHOP_SCREEN")):
            self._floor = None
            self._entries.clear()
            return

        floor = gs.get("floor")
        if isinstance(floor, int):
            if self._floor is None:
                self._floor = floor
            elif floor != self._floor:
                self._floor = floor
                self._entries.clear()

    def append_suggestion(self, *, scene: Any, actions: Any, reason: Any) -> None:
        s = str(scene).strip() if scene is not None else ""
        a = actions if isinstance(actions, list) else []
        r = str(reason).strip() if reason is not None else ""
        a2 = [str(x).strip() for x in a if str(x).strip()]
        if (not s) and (not a2) and (not r):
            return
        self._entries.append({"scene": s, "actions": a2, "reason": r})
        while len(self._entries) > int(self.max_entries):
            self._entries.popleft()

    def to_list(self) -> list[dict[str, Any]]:
        return list(self._entries)


def _parse_action_reason_plan_strict_json(raw_text: str) -> SuggestionResultV04:
    """Strict JSON parser for v0.4 single-action output.

    Expected shape (strict):
      {"action": <action_object>, "action_summary": "<string>", "reason": "<string>", "plan": "<string>"}
    """
    errors: list[str] = []
    cleaned = strip_code_fences(raw_text or "")

    obj = extract_first_json_object(cleaned)
    if obj is None:
        return SuggestionResultV04(
            action={},
            action_summary="",
            reason="",
            plan="",
            errors=["LLM output is not a JSON object (strict mode)."],
        )

    # Strict top-level keys.
    if set(obj.keys()) != {"action", "action_summary", "reason", "plan"}:
        errors.append(
            "Top-level keys must be exactly ['action','action_summary','reason','plan'], "
            f"got: {sorted(obj.keys())}"
        )

    action_raw = obj.get("action")
    action_summary_raw = obj.get("action_summary")
    reason_raw = obj.get("reason")
    plan_raw = obj.get("plan")

    action: dict[str, Any] = {}
    if isinstance(action_raw, dict):
        action = dict(action_raw)
    else:
        errors.append("action must be an object")

    action_summary = ""
    if isinstance(action_summary_raw, str) and action_summary_raw.strip():
        action_summary = action_summary_raw.strip()
        if "\n" in action_summary or "\r" in action_summary:
            errors.append("action_summary must be a single line (no newlines)")
    else:
        errors.append("action_summary must be a non-empty string")

    reason = ""
    if isinstance(reason_raw, str):
        reason = reason_raw.strip()
    else:
        errors.append("reason must be a string")

    plan = ""
    if isinstance(plan_raw, str):
        plan = plan_raw.strip()
    else:
        errors.append("plan must be a string")

    memory = obj.get("memory")
    memory_dict = dict(memory) if isinstance(memory, dict) else None

    return SuggestionResultV04(
        action=action,
        action_summary=action_summary,
        reason=reason,
        plan=plan,
        errors=errors,
        memory=memory_dict,
    )


@dataclass(frozen=True)
class DeckSummaryResult:
    """Result of a dedicated deck summary request."""

    deck_summary: dict[str, Any]
    errors: list[str]
    raw: str = ""


def _parse_deck_summary_only_strict_json(raw_text: str) -> DeckSummaryResult:
    """Parse strict deck-summary-only JSON.

    Expected shape (strict):
      {"memory":{"deck_summary":{"summary":"...","key_cards":["..."],"archetype":"..."}}}
    """
    cleaned = strip_code_fences(raw_text or "")
    obj = extract_first_json_object(cleaned)
    if obj is None:
        return DeckSummaryResult(
            deck_summary={},
            errors=["LLM output is not a JSON object (deck_summary strict mode)."],
            raw=cleaned,
        )

    # Strict top-level keys.
    if set(obj.keys()) != {"memory"}:
        return DeckSummaryResult(
            deck_summary={},
            errors=[
                f"DECK_SUMMARY: top-level keys must be ['memory'], got: {sorted(obj.keys())}"
            ],
            raw=cleaned,
        )

    mem = obj.get("memory")
    if not isinstance(mem, dict):
        return DeckSummaryResult(
            deck_summary={},
            errors=["DECK_SUMMARY: memory must be an object"],
            raw=cleaned,
        )

    if set(mem.keys()) != {"deck_summary"}:
        return DeckSummaryResult(
            deck_summary={},
            errors=[
                f"DECK_SUMMARY: memory keys must be ['deck_summary'], got: {sorted(mem.keys())}"
            ],
            raw=cleaned,
        )

    ds = mem.get("deck_summary")
    if not isinstance(ds, dict):
        return DeckSummaryResult(
            deck_summary={},
            errors=["DECK_SUMMARY: memory.deck_summary must be an object"],
            raw=cleaned,
        )

    # Strict deck_summary keys (allow optional 'archetype').
    required_keys = {"summary", "key_cards"}
    allowed_keys = {"summary", "key_cards", "archetype"}
    ds_keys = set(ds.keys())
    if not required_keys.issubset(ds_keys) or any(k not in allowed_keys for k in ds_keys):
        return DeckSummaryResult(
            deck_summary={},
            errors=[
                "DECK_SUMMARY: memory.deck_summary keys must include ['summary','key_cards'] "
                "and may optionally include ['archetype']; "
                f"got: {sorted(ds.keys())}"
            ],
            raw=cleaned,
        )

    summary = ds.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        return DeckSummaryResult(
            deck_summary={},
            errors=[
                "DECK_SUMMARY: memory.deck_summary.summary must be a non-empty string"
            ],
            raw=cleaned,
        )

    key_cards_raw = ds.get("key_cards")
    if not isinstance(key_cards_raw, list):
        return DeckSummaryResult(
            deck_summary={},
            errors=[
                "DECK_SUMMARY: memory.deck_summary.key_cards must be a list of strings"
            ],
            raw=cleaned,
        )

    key_cards: list[str] = []
    for i, x in enumerate(key_cards_raw):
        if not isinstance(x, str) or not x.strip():
            return DeckSummaryResult(
                deck_summary={},
                errors=[
                    f"DECK_SUMMARY: memory.deck_summary.key_cards[{i}] must be a non-empty string"
                ],
                raw=cleaned,
            )
        key_cards.append(x.strip())

    if len(key_cards) > 5:
        return DeckSummaryResult(
            deck_summary={},
            errors=[
                "DECK_SUMMARY: memory.deck_summary.key_cards must have at most 5 items"
            ],
            raw=cleaned,
        )

    archetype = ds.get("archetype")
    if archetype is not None:
        if not isinstance(archetype, str) or not archetype.strip():
            return DeckSummaryResult(
                deck_summary={},
                errors=[
                    "DECK_SUMMARY: memory.deck_summary.archetype must be a non-empty string if provided"
                ],
                raw=cleaned,
            )

    out: dict[str, Any] = {"summary": summary.strip(), "key_cards": key_cards}
    if isinstance(archetype, str) and archetype.strip():
        out["archetype"] = archetype.strip()

    return DeckSummaryResult(
        deck_summary=out,
        errors=[],
        raw=cleaned,
    )


def _action_obj_type(action: dict[str, Any]) -> str:
    t = action.get("type")
    return str(t).strip().upper() if isinstance(t, str) else ""


def _action_obj_to_display(action: dict[str, Any]) -> str:
    """Human-friendly one-line summary (used for UI display + turn history)."""
    t = _action_obj_type(action)
    if t == "PLAY":
        cu = action.get("card_uuid")
        if isinstance(cu, str) and cu.strip():
            return f"PLAY_UUID {cu.strip()}"
        return "PLAY_UUID <missing>"
    if t == "END":
        return "END"
    if t == "WAIT":
        frames = action.get("frames")
        if isinstance(frames, int):
            return f"WAIT {frames}"
        return "WAIT"
    if t == "CHOOSE":
        if isinstance(action.get("choice_index"), int):
            return f"CHOOSE {int(action['choice_index'])}"
        cn = action.get("choice_name")
        if isinstance(cn, str) and cn.strip():
            return f"CHOOSE {cn.strip()}"
        return "CHOOSE <missing>"
    if t == "SKIP":
        return "SKIP"
    if t == "PROCEED":
        return "PROCEED"
    if t == "CONFIRM":
        return "CONFIRM"
    if t == "RETURN":
        return "RETURN"
    if t == "CANCEL":
        return "CANCEL"
    if t == "LEAVE":
        return "LEAVE"
    if t == "STATE":
        return "STATE"
    if t == "POTION":
        mode = action.get("mode")
        slot = action.get("slot")
        if isinstance(mode, str) and isinstance(slot, int):
            ti = action.get("target_index")
            if isinstance(ti, int):
                return f"POTION {mode.strip()} {slot} {ti}"
            return f"POTION {mode.strip()} {slot}"
        return "POTION <invalid>"
    return f"{t or '<missing type>'}"


def _combat_hand_index_by_uuid(state: dict[str, Any], card_uuid: str) -> int | None:
    """Return 1-based hand index for the card_uuid in current COMBAT hand."""
    gs = _safe_dict(state.get("game_state"))
    cs = _safe_dict(gs.get("combat_state"))
    hand = _safe_list(cs.get("hand"))
    u = (card_uuid or "").strip()
    if not u:
        return None
    for i, c in enumerate(hand):
        if not isinstance(c, dict):
            continue
        cu = c.get("uuid")
        if isinstance(cu, str) and cu.strip() == u:
            return i + 1
    return None


def _combat_hand_card_by_uuid(
    state: dict[str, Any], card_uuid: str
) -> dict[str, Any] | None:
    """Return the hand card dict for card_uuid in current COMBAT hand (best-effort)."""
    gs = _safe_dict(state.get("game_state"))
    cs = _safe_dict(gs.get("combat_state"))
    hand = _safe_list(cs.get("hand"))
    u = (card_uuid or "").strip()
    if not u:
        return None
    for c in hand:
        if not isinstance(c, dict):
            continue
        cu = c.get("uuid")
        if isinstance(cu, str) and cu.strip() == u:
            return c
    return None


def _validate_action_obj(
    *,
    action: dict[str, Any],
    scene_type: str,
    state: dict[str, Any],
    allowed_verbs: set[str],
) -> list[str]:
    """Validate one action object; returns list of errors (empty if valid)."""
    errors: list[str] = []
    t = _action_obj_type(action)
    if not t:
        return ["Missing required field: type"]

    # Global key guards (best-effort). We enforce per-type allowed keys to reduce drift.
    def _only_keys(allowed: set[str]) -> None:
        extra = [k for k in action.keys() if k not in allowed]
        if extra:
            errors.append(f"{t}: extra keys not allowed: {sorted(extra)}")

    if t == "PLAY":
        _only_keys({"type", "card_uuid", "target_index"})
        cu = action.get("card_uuid")
        if not isinstance(cu, str) or not cu.strip():
            errors.append("PLAY: card_uuid must be a non-empty string")
        else:
            # In COMBAT we require the card to exist in the current hand snapshot.
            if scene_type == "COMBAT":
                idx = _combat_hand_index_by_uuid(state, cu)
                if idx is None:
                    errors.append(f"PLAY: card_uuid not found in current hand: {cu}")
        ti = action.get("target_index")
        if ti is not None and not isinstance(ti, int):
            errors.append("PLAY: target_index must be an int if provided")

        # COMBAT state-aware targeting rules:
        # - If the card's has_target is false, action must omit target_index entirely.
        # - If the card's has_target is true, action must include target_index.
        if (
            scene_type == "COMBAT"
            and isinstance(cu, str)
            and cu.strip()
            and ("card_uuid" in action)
        ):
            card = _combat_hand_card_by_uuid(state, cu)
            if isinstance(card, dict):
                has_t = card.get("has_target")
                if has_t is False:
                    if "target_index" in action:
                        errors.append(
                            "PLAY: The card corresponding to the given card_uuid has has_target=false, "
                            "so the action must not include target_index."
                        )
                elif has_t is True:
                    if "target_index" not in action:
                        errors.append(
                            "PLAY: The card corresponding to the given card_uuid has has_target=true, "
                            "so the action must include target_index."
                        )

        if allowed_verbs and "play" not in allowed_verbs:
            errors.append("PLAY: verb 'play' not in available_commands")
        return errors

    if t == "END":
        _only_keys({"type"})
        if allowed_verbs and "end" not in allowed_verbs:
            errors.append("END: verb 'end' not in available_commands")
        return errors

    if t == "WAIT":
        _only_keys({"type", "frames"})
        frames = action.get("frames")
        if frames is not None and not isinstance(frames, int):
            errors.append("WAIT: frames must be an int if provided")
        if allowed_verbs and "wait" not in allowed_verbs:
            errors.append("WAIT: verb 'wait' not in available_commands")
        return errors

    if t == "CHOOSE":
        _only_keys({"type", "choice_index", "choice_name"})
        has_i = "choice_index" in action and isinstance(action.get("choice_index"), int)
        has_n = (
            "choice_name" in action
            and isinstance(action.get("choice_name"), str)
            and str(action.get("choice_name")).strip()
        )
        if has_i and has_n:
            errors.append(
                "CHOOSE: provide either choice_index or choice_name, not both"
            )
        if not has_i and not has_n:
            errors.append(
                "CHOOSE: must provide choice_index (int) or choice_name (str)"
            )
        if allowed_verbs and "choose" not in allowed_verbs:
            errors.append("CHOOSE: verb 'choose' not in available_commands")
        return errors

    if t in ("SKIP", "PROCEED", "CONFIRM", "RETURN", "CANCEL", "LEAVE", "STATE"):
        _only_keys({"type"})
        verb = t.lower()
        if allowed_verbs and verb not in allowed_verbs:
            errors.append(f"{t}: verb {verb!r} not in available_commands")
        return errors

    if t == "POTION":
        _only_keys({"type", "mode", "slot", "target_index"})
        mode = action.get("mode")
        if not isinstance(mode, str) or mode.strip().lower() not in ("use", "discard"):
            errors.append("POTION: mode must be 'use' or 'discard'")
        slot = action.get("slot")
        if not isinstance(slot, int):
            errors.append("POTION: slot must be an int")
        ti = action.get("target_index")
        if ti is not None and not isinstance(ti, int):
            errors.append("POTION: target_index must be an int if provided")

        # State-aware targeting rules (all scenes):
        # - If the potion at the given slot has requires_target=false, action must omit target_index.
        # - If the potion has requires_target=true, action must include target_index.
        if isinstance(slot, int) and slot >= 0:
            gs = _safe_dict(state.get("game_state"))
            potions = _safe_list(gs.get("potions"))
            if 0 <= slot < len(potions):
                p = potions[slot]
                if isinstance(p, dict) and not _is_empty_potion_slot(p):
                    rt = p.get("requires_target")
                    if rt is False:
                        if "target_index" in action:
                            errors.append(
                                "POTION: The potion at the given slot has requires_target=false, "
                                "so the action must not include target_index. (requires_target=false)"
                            )
                    elif rt is True:
                        if "target_index" not in action:
                            errors.append(
                                "POTION: The potion at the given slot has requires_target=true, "
                                "so the action must include target_index. (requires_target=true)"
                            )
        if allowed_verbs and "potion" not in allowed_verbs:
            errors.append("POTION: verb 'potion' not in available_commands")
        return errors

    return [f"Unsupported action type: {t}"]


def _safe_dict(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _safe_list(v: Any) -> list[Any]:
    return v if isinstance(v, list) else []


def _is_empty_potion_slot(p: Any) -> bool:
    """Best-effort detection of empty potion slots in CommunicationMod state."""
    if not isinstance(p, dict):
        return True
    pid = p.get("id")
    name = p.get("name")
    pid_s = pid.strip().lower() if isinstance(pid, str) else ""
    name_s = name.strip().lower() if isinstance(name, str) else ""
    # CommunicationMod commonly uses "Potion Slot" to represent an empty slot.
    if pid_s == "potion slot" or name_s == "potion slot":
        return True
    # Chinese UI label sometimes appears in localizations.
    if name_s in ("药水栏",):
        return True
    return False


def _consume_map_selected_choice_summary(
    *, game_state: dict[str, Any], choice_summary: dict[str, Any]
) -> dict[str, Any]:
    """Consume the chosen map node from a per-choice map_summary entry for persisted memory.

    We keep `map_summary.py` (MAP decision-time comparison) unchanged, but when persisting
    the selected choice into cross-scene memory, we shift semantics to be "from_next_step":
    - paths_to_next_checkpoint: drop the chosen node itself (start) from each path.
    - nearest_specials: recompute BFS distances starting from the chosen node's children (distance=0).
    - to_boss_max_counts: subtract the chosen node's own symbol contribution from relevant count.
    """

    def _coord_from_obj(o: Any) -> tuple[int, int] | None:
        if not isinstance(o, dict):
            return None
        x = o.get("x")
        y = o.get("y")
        if isinstance(x, int) and isinstance(y, int):
            return (x, y)
        return None

    def _build_graph(gs: dict[str, Any]) -> dict[tuple[int, int], dict[str, Any]]:
        graph: dict[tuple[int, int], dict[str, Any]] = {}
        for raw in _safe_list(gs.get("map")):
            if not isinstance(raw, dict):
                continue
            x = raw.get("x")
            y = raw.get("y")
            if not (isinstance(x, int) and isinstance(y, int)):
                continue
            sym = str(raw.get("symbol", "") or "")
            children: list[tuple[int, int]] = []
            for c in _safe_list(raw.get("children")):
                if not isinstance(c, dict):
                    continue
                cx = c.get("x")
                cy = c.get("y")
                if isinstance(cx, int) and isinstance(cy, int):
                    children.append((cx, cy))
            graph[(x, y)] = {"symbol": sym, "children": children}
        return graph

    def _infer_children_from_paths(
        start: tuple[int, int], paths: list[Any]
    ) -> list[tuple[int, int]]:
        kids: list[tuple[int, int]] = []
        seen: set[tuple[int, int]] = set()
        for p in paths:
            if not isinstance(p, list) or len(p) < 2:
                continue
            c0 = _coord_from_obj(p[0])
            c1 = _coord_from_obj(p[1])
            if c0 == start and c1 is not None and c1 not in seen:
                seen.add(c1)
                kids.append(c1)
        return kids

    def _bfs_nearest_specials(
        *,
        graph: dict[tuple[int, int], dict[str, Any]],
        starts: list[tuple[int, int]],
        max_depth: int = 200,
    ) -> dict[str, int | None]:
        targets = {"rest": "R", "chest": "T", "shop": "$", "elite": "E"}
        dist: dict[str, int | None] = {k: None for k in targets.keys()}
        if not starts:
            return dist

        q: deque[tuple[tuple[int, int], int]] = deque()
        seen: set[tuple[int, int]] = set()
        for s in starts:
            q.append((s, 0))
            seen.add(s)

        while q:
            coord, d = q.popleft()
            if d > max_depth:
                break

            node = graph.get(coord)
            sym = str(node.get("symbol", "") or "") if isinstance(node, dict) else ""
            for name, want in targets.items():
                if dist[name] is None and sym == want:
                    dist[name] = d

            if all(v is not None for v in dist.values()):
                break

            if not isinstance(node, dict):
                continue
            for child in node.get("children") or []:
                if not (isinstance(child, tuple) and len(child) == 2):
                    continue
                if child in seen:
                    continue
                seen.add(child)
                q.append((child, d + 1))

        return dist

    if not isinstance(choice_summary, dict) or not choice_summary:
        return {}

    start_node = _safe_dict(choice_summary.get("start_node"))
    start = _coord_from_obj(start_node)
    if start is None:
        return dict(choice_summary)

    graph = _build_graph(game_state)
    children: list[tuple[int, int]] = []
    node = graph.get(start)
    if isinstance(node, dict):
        children = [
            c
            for c in (node.get("children") or [])
            if isinstance(c, tuple) and len(c) == 2
        ]

    paths = choice_summary.get("paths_to_next_checkpoint")
    paths_list = paths if isinstance(paths, list) else []
    if not children:
        children = _infer_children_from_paths(start, paths_list)

    # Shift paths: drop the chosen node itself from each path when it matches.
    new_paths: list[list[dict[str, Any]]] = []
    for p in paths_list:
        if not isinstance(p, list):
            continue
        if not p:
            continue
        c0 = _coord_from_obj(p[0])
        if c0 == start:
            rest = p[1:]
        else:
            rest = p
        # Keep only dict nodes to preserve JSON shape.
        cleaned = [n for n in rest if isinstance(n, dict)]
        new_paths.append(cleaned)

    # Shift nearest_specials: recompute distances starting from children at distance=0.
    new_nearest = _bfs_nearest_specials(graph=graph, starts=children)

    # Shift max counts: subtract the chosen node's own contribution.
    new_counts: dict[str, Any] = {}
    counts = _safe_dict(choice_summary.get("to_boss_max_counts"))
    for k, v in counts.items():
        new_counts[str(k)] = v
    sym = str(start_node.get("symbol", "") or "")
    sym_to_key = {
        "E": "elites",
        "M": "monsters",
        "?": "events",
        "$": "shops",
        "R": "rests",
    }
    key = sym_to_key.get(sym)
    if key is not None and isinstance(new_counts.get(key), int):
        new_counts[key] = max(0, int(new_counts.get(key)) - 1)

    out = dict(choice_summary)
    out["paths_to_next_checkpoint"] = new_paths
    out["nearest_specials"] = new_nearest
    out["to_boss_max_counts"] = new_counts

    # Optional breadcrumb for debugging (bounded elsewhere by prompt size).
    w = out.get("warnings")
    if isinstance(w, list):
        if "memory_consumed_start_node" not in w:
            w2 = [*w, "memory_consumed_start_node"]
            out["warnings"] = w2
    return out


def _norm_command_token(v: Any) -> str:
    if not isinstance(v, str):
        return ""
    return v.strip().lower()


def _command_name(command: str) -> str:
    # Command verb is the first token.
    if not isinstance(command, str):
        return ""
    parts = command.strip().split()
    return parts[0].strip().lower() if parts else ""


def _infer_scene_type(game_state: dict[str, Any]) -> str:
    """Infer the actual scene type from game_state.

    When screen_type is "NONE", we check room_phase to determine the actual scene.
    This handles the case where combat has screen_type="NONE" but room_phase="COMBAT".
    """
    screen_type = str(game_state.get("screen_type", "")).strip().upper()

    # If screen_type is explicit and not NONE, use it.
    if screen_type and screen_type != "NONE":
        return screen_type

    # When screen_type is NONE, infer from room_phase.
    room_phase = str(game_state.get("room_phase", "")).strip().upper()
    if room_phase == "COMBAT":
        return "COMBAT"

    # Fallback: return NONE if we can't infer.
    return screen_type if screen_type else "NONE"


@dataclass(frozen=True)
class DeckFingerprint:
    """Stable deck fingerprint used to detect additions/removals/upgrades.

    - Prefer uuid-based identity when available.
    - Fallback to a coarse (id/name + upgrades) counter when uuid is missing.
    """

    by_uuid: dict[str, int]
    uuid_to_name: dict[str, str]
    fallback_counts: dict[str, int]


def _deck_fingerprint_from_state(state: dict[str, Any]) -> DeckFingerprint | None:
    gs = _safe_dict(state.get("game_state"))
    deck = _safe_list(gs.get("deck"))
    if not deck:
        return None

    by_uuid: dict[str, int] = {}
    uuid_to_name: dict[str, str] = {}
    fallback_counts: dict[str, int] = {}

    for c in deck:
        if not isinstance(c, dict):
            continue
        upgrades = c.get("upgrades")
        up = upgrades if isinstance(upgrades, int) else 0
        uuid_v = c.get("uuid")
        name_v = c.get("name")
        cid_v = c.get("id")

        if isinstance(uuid_v, str) and uuid_v.strip():
            u = uuid_v.strip()
            by_uuid[u] = up
            if isinstance(name_v, str) and name_v.strip():
                uuid_to_name[u] = name_v.strip()
            continue

        # Fallback: count by (id/name + upgrades). This is best-effort and may merge copies.
        base = None
        if isinstance(cid_v, str) and cid_v.strip():
            base = cid_v.strip()
        elif isinstance(name_v, str) and name_v.strip():
            base = name_v.strip()
        else:
            continue
        key = f"{base}@{up}"
        fallback_counts[key] = int(fallback_counts.get(key, 0)) + 1

    # If we couldn't fingerprint anything meaningful, treat as absent.
    if (not by_uuid) and (not fallback_counts):
        return None

    return DeckFingerprint(
        by_uuid=by_uuid, uuid_to_name=uuid_to_name, fallback_counts=fallback_counts
    )


def _format_deck_change_notes(
    prev: DeckFingerprint | None, cur: DeckFingerprint
) -> str:
    if prev is None:
        return "deck_change_notes: initial deck snapshot"

    added: list[str] = []
    removed: list[str] = []
    upgraded: list[str] = []

    prev_uuids = set(prev.by_uuid.keys())
    cur_uuids = set(cur.by_uuid.keys())

    for u in sorted(cur_uuids - prev_uuids):
        name = cur.uuid_to_name.get(u) or "<unknown>"
        added.append(f"+ {name} (uuid={u})")

    for u in sorted(prev_uuids - cur_uuids):
        name = prev.uuid_to_name.get(u) or "<unknown>"
        removed.append(f"- {name} (uuid={u})")

    for u in sorted(prev_uuids & cur_uuids):
        pu = prev.by_uuid.get(u)
        cu = cur.by_uuid.get(u)
        if isinstance(pu, int) and isinstance(cu, int) and pu != cu:
            name = cur.uuid_to_name.get(u) or prev.uuid_to_name.get(u) or "<unknown>"
            upgraded.append(f"^ {name} (upgrades {pu} -> {cu}, uuid={u})")

    # Fallback counts (coarse add/remove, because we can't reliably detect upgrades without uuid).
    prev_fb = prev.fallback_counts
    cur_fb = cur.fallback_counts
    fb_added: list[str] = []
    fb_removed: list[str] = []
    for k in sorted(set(cur_fb.keys()) | set(prev_fb.keys())):
        a = int(cur_fb.get(k, 0))
        b = int(prev_fb.get(k, 0))
        if a > b:
            fb_added.append(f"+ {k} x{a - b}")
        elif b > a:
            fb_removed.append(f"- {k} x{b - a}")

    def _cap(xs: list[str], n: int = 5) -> list[str]:
        return xs[:n]

    lines: list[str] = ["deck_change_notes:"]
    if upgraded:
        lines.append("upgraded:")
        lines.extend(_cap(upgraded))
    if added or fb_added:
        lines.append("added:")
        lines.extend(_cap(added + fb_added))
    if removed or fb_removed:
        lines.append("removed:")
        lines.extend(_cap(removed + fb_removed))

    # Keep it short; if nothing detected, still return a marker.
    if len(lines) == 1:
        return "deck_change_notes: (no detectable changes)"
    return "\n".join(lines)


def _check_intent_valid(state: dict[str, Any]) -> tuple[bool, str]:
    """Check if monster intents in COMBAT scene are valid.

    Returns (is_valid, reason).
    Invalid intents include:
    - "debug" literal value
    - non-string type
    - empty or None values

    Only applies to COMBAT scene; other scenes always return (True, "").
    """
    game_state = _safe_dict(state.get("game_state"))
    scene_type = _infer_scene_type(game_state)

    # Only check intents in COMBAT scene
    if scene_type != "COMBAT":
        return True, ""

    combat_state = _safe_dict(game_state.get("combat_state"))
    monsters = _safe_list(combat_state.get("monsters"))

    for idx, monster in enumerate(monsters):
        if not isinstance(monster, dict):
            continue

        intent = monster.get("intent")

        # Check for "debug" literal
        if isinstance(intent, str) and intent.strip().lower() == "debug":
            return (False, f"Monster {idx} has intent='debug' (debug value detected)")

        # Check for non-string, empty, or None
        if not isinstance(intent, str):
            return (
                False,
                f"Monster {idx} has invalid intent type ({type(intent).__name__})",
            )

        if not intent.strip():
            return (False, f"Monster {idx} has empty intent")

    return True, ""


def _retry_state_fetch(max_retries: int = 3, backoff_seconds: float = 0.5) -> bool:
    """Attempt to fetch a fresh state by sending STATE command.

    Returns True if retry was initiated, False if no retries were performed.
    This is a best-effort retry mechanism; the actual state update
    will come asynchronously via stdin and be processed by the main loop.

    Note: This should only be called from the main thread or when
    no other state-sensitive operations are in progress.
    """
    if max_retries <= 0:
        logger.debug("No retries requested for STATE fetch")
        return False

    logger.info(
        "Initiating STATE fetch retry: max_retries=%d, backoff=%.2fs",
        max_retries,
        backoff_seconds,
    )

    for attempt in range(max_retries):
        try:
            logger.debug(f"STATE fetch attempt {attempt + 1}/{max_retries}")
            send_command("STATE")

            # Wait before retry (except for last attempt)
            if attempt < max_retries - 1:
                time.sleep(backoff_seconds)

            logger.debug(f"STATE command sent (attempt {attempt + 1}/{max_retries})")
            return True

        except Exception as e:
            logger.warning(f"STATE fetch attempt {attempt + 1} failed: {e}")

            # Last attempt failed completely
            if attempt == max_retries - 1:
                logger.error("All STATE fetch retry attempts failed")
                return False

            # Wait before retry
            time.sleep(backoff_seconds)

    return False


def _dedup_preserve_case(names: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for n in names:
        key = n.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(n)
    return out


def _combat_entities_for_knowledge(
    state: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """Return (hand_card_names, power_names_in_combat) for COMBAT knowledge lookup."""
    game_state = _safe_dict(state.get("game_state"))
    combat_state = _safe_dict(game_state.get("combat_state"))
    hand = _safe_list(combat_state.get("hand"))
    monsters = _safe_list(combat_state.get("monsters"))
    player = _safe_dict(combat_state.get("player"))

    hand_names: list[str] = []
    for c in hand:
        if isinstance(c, dict):
            n = c.get("name")
            if isinstance(n, str) and n.strip():
                hand_names.append(n.strip())

    power_names: list[str] = []
    for p in _safe_list(player.get("powers")):
        if isinstance(p, dict):
            n = p.get("name")
            if isinstance(n, str) and n.strip():
                power_names.append(n.strip())
    for m in monsters:
        if not isinstance(m, dict):
            continue
        for p in _safe_list(m.get("powers")):
            if isinstance(p, dict):
                n = p.get("name")
                if isinstance(n, str) and n.strip():
                    power_names.append(n.strip())

    return _dedup_preserve_case(hand_names), _dedup_preserve_case(power_names)


def _combat_monster_names_for_knowledge(state: dict[str, Any]) -> list[str]:
    """Return monster display names in COMBAT for enemy knowledge lookup.

    Notes:
    - Ignores monsters with is_gone == true (per user requirement).
    - Does NOT filter by HP; dead monsters can remain in the list and still matter for context.
    """
    game_state = _safe_dict(state.get("game_state"))
    combat_state = _safe_dict(game_state.get("combat_state"))
    monsters = _safe_list(combat_state.get("monsters"))

    out: list[str] = []
    for m in monsters:
        if not isinstance(m, dict):
            continue
        if m.get("is_gone") is True:
            continue
        n = m.get("name")
        if isinstance(n, str) and n.strip():
            out.append(n.strip())
    return _dedup_preserve_case(out)


def _extract_relic_names(state: dict[str, Any]) -> list[str]:
    gs = _safe_dict(state.get("game_state"))
    relics = _safe_list(gs.get("relics"))
    out: list[str] = []
    for r in relics:
        if isinstance(r, dict):
            n = r.get("name")
            if isinstance(n, str) and n.strip():
                out.append(n.strip())
    return _dedup_preserve_case(out)


def _extract_potion_names(state: dict[str, Any]) -> list[str]:
    gs = _safe_dict(state.get("game_state"))
    potions = _safe_list(gs.get("potions"))
    out: list[str] = []
    for p in potions:
        if not isinstance(p, dict):
            continue
        pid = p.get("id")
        # Exclude empty slot markers.
        if isinstance(pid, str) and pid.strip().lower() == "potion slot":
            continue
        n = p.get("name")
        if not isinstance(n, str) or not n.strip():
            continue
        if n.strip().lower() in ("potion slot", "药水栏"):
            continue
        out.append(n.strip())
    return _dedup_preserve_case(out)


def _pretty_json_text(obj: Any, *, max_chars: int = 12000) -> str:
    """Pretty JSON string for prompt injection (best-effort, bounded)."""
    if obj is None:
        return ""
    try:
        txt = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)
    except Exception:
        txt = str(obj)
    txt = txt.strip()
    if isinstance(max_chars, int) and max_chars > 0 and len(txt) > max_chars:
        return txt[:max_chars] + "\n...(truncated)..."
    return txt


def _build_v04_knowledge_payload(
    kb: KnowledgeBase | None, *, scene_type: str, state: dict[str, Any]
) -> dict[str, Any]:
    """Build v0.4 knowledge payload with split blocks:

    - relevant_knowledge (text): all scenes, including COMBAT
    - character_knowledge (text): all scenes (archetype JSON pretty text)
    - combat_knowledge_json (dict): COMBAT only
    """
    if kb is None:
        return {}

    gs = _safe_dict(state.get("game_state"))
    character = gs.get("class") if isinstance(gs.get("class"), str) else None

    relevant_text = ""
    character_text = ""
    combat_json: dict[str, Any] | None = None

    st = str(scene_type or "").strip().upper()
    if st == "COMBAT":
        hand_cards, power_names = _combat_entities_for_knowledge(state)
        relic_names = _extract_relic_names(state)
        potion_names = _extract_potion_names(state)
        relevant_text = str(
            kb.build_relevant_knowledge(
                character=None,
                cards=hand_cards,
                powers=power_names,
                relics=relic_names,
                potions=potion_names,
            ).get("relevant_knowledge", "")
            or ""
        ).strip()
        combat_json = _build_combat_knowledge_payload(kb, state)
    else:
        entities = extract_prompt_entities(state)
        relevant_text = str(
            kb.build_relevant_knowledge(
                character=None,
                cards=(
                    entities.get("cards")
                    if isinstance(entities.get("cards"), list)
                    else None
                ),
                powers=(
                    entities.get("powers")
                    if isinstance(entities.get("powers"), list)
                    else None
                ),
                relics=(
                    entities.get("relics")
                    if isinstance(entities.get("relics"), list)
                    else None
                ),
                potions=(
                    entities.get("potions")
                    if isinstance(entities.get("potions"), list)
                    else None
                ),
            ).get("relevant_knowledge", "")
            or ""
        ).strip()

    if character:
        arch = kb.query_archetype(character)
        if isinstance(arch, dict) and arch:
            character_text = _pretty_json_text(arch)

    payload: dict[str, Any] = {
        "relevant_knowledge": relevant_text,
        "character_knowledge": character_text,
    }
    if st == "COMBAT":
        payload["combat_knowledge_json"] = combat_json or {}
    return payload


def _build_combat_knowledge_payload(
    kb: KnowledgeBase, state: dict[str, Any]
) -> dict[str, Any]:
    """Build structured combat knowledge (no archetypes)."""
    hand_cards, power_names = _combat_entities_for_knowledge(state)
    monster_names = _combat_monster_names_for_knowledge(state)

    card_descriptions: dict[str, str] = {}
    for name in hand_cards:
        v = kb.query_card(name)
        if isinstance(v, str) and v.strip():
            card_descriptions[name] = v.strip()

    power_definitions: dict[str, str] = {}
    for name in power_names:
        v = kb.query_power(name)
        if isinstance(v, str) and v.strip():
            power_definitions[name] = v.strip()

    monster_knowledge: dict[str, Any] = {}
    for name in monster_names:
        v = kb.query_enemy(name)
        if isinstance(v, dict) and v:
            monster_knowledge[name] = v

    return {
        "card_descriptions": card_descriptions,
        "power_definitions": power_definitions,
        "monster_knowledge": monster_knowledge,
    }


class SuggestionGenerator:
    """Asynchronous LLM suggestion generator (single in-flight task)."""

    def __init__(
        self,
        *,
        prompt_engine: Any,
        llm_client: Any,
        routing_config: LLMRoutingConfig | None = None,
        llm_client_factory: Callable[[Any], Any] | None = None,
        knowledge_base: KnowledgeBase | None = None,
        min_interval_seconds: float = 1.0,
        supported_screen_types: Optional[set[str]] = None,
        stream_handler: Callable[[str, str], None] | None = None,
        trace_recorder: Any | None = None,
    ) -> None:
        self.prompt_engine = prompt_engine
        self.llm_client = llm_client
        self.routing_config = routing_config
        self.llm_client_factory = llm_client_factory or create_llm_client
        self.knowledge_base = knowledge_base
        self.stream_handler = stream_handler
        self.trace_recorder = trace_recorder

        self.min_interval_seconds = float(min_interval_seconds)
        self.supported_screen_types = (
            {s.strip().upper() for s in supported_screen_types}
            if supported_screen_types is not None
            else None
        )

        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="llm_suggestion"
        )
        self._lock = threading.Lock()
        self._current_future: Future[SuggestionResultV04] | None = None
        self._generation_id = 0
        self._last_submit_ts = 0.0

        # Per-combat per-turn prompt history (LLM suggestions only).
        # v0.4 Turn Memory wants up to 15 records (latest-first in prompt).
        self._combat_turn_history = TurnHistoryBuffer(max_entries=15)

        # Reward-flow rolling history (across COMBAT_REWARD <-> CARD_REWARD).
        self._reward_flow_history = RewardFlowHistoryBuffer(max_entries=5)

        # Shop-flow rolling history (across SHOP_ROOM <-> SHOP_SCREEN).
        self._shop_flow_history = ShopFlowHistoryBuffer(max_entries=5)

        # Deck summary memory (updated only when needed).
        self._deck_summary: dict[str, Any] | None = None
        self._deck_fingerprint: DeckFingerprint | None = None
        # Only becomes True after we have a deck snapshot (so we don't block scenes without deck info).
        self._deck_summary_needs_update: bool = False
        self._deck_change_notes: str = ""
        self._deck_summary_future: Future[Any] | None = None

        # T6: Intent validation retry state
        self._intent_validation_failed: bool = False

        # v0.4: Room history + last_plan (unified, across scenes).
        self._room_history_max_entries: int = 10
        self._room_history: deque[dict[str, Any]] = deque()
        self._room_key: tuple[Any, Any, Any] | None = None
        self._last_plan: str = ""

        # v0.4: Map summary global memory (persisted; recomputed only on MAP screens).
        # NOTE: We purposely avoid recomputing on non-MAP screens because those states often
        # don't include map data (map/next_nodes), which would overwrite the cache with empty output.
        self._map_summary_obj: dict[str, Any] | None = None
        self._map_selected: dict[str, Any] | None = None

        # T2: per-effective-config LLM client cache
        self._client_cache: dict[
            tuple[object, object, object, object, object, object, object], Any
        ] = {}

    def _select_llm_client_for_scene(self, scene_type: str) -> Any:
        """Return an LLM client for a scene based on routing_config (if present)."""
        if self.routing_config is None:
            return self.llm_client

        cfg = self.routing_config.effective_config(scene_type)
        key = (
            getattr(cfg, "provider", None),
            getattr(cfg, "model", None),
            getattr(cfg, "base_url", None),
            getattr(cfg, "temperature", None),
            getattr(cfg, "max_tokens", None),
            getattr(cfg, "timeout_seconds", None),
            getattr(cfg, "api_key", None),
        )
        cached = self._client_cache.get(key)
        if cached is not None:
            return cached
        client = self.llm_client_factory(cfg)
        self._client_cache[key] = client
        return client

    def _emit_stream(self, gen_id: int, kind: str, text: str) -> None:
        """Emit a stream event iff this generation is still current."""
        if self.stream_handler is None:
            return
        with self._lock:
            if gen_id != self._generation_id:
                return
        try:
            self.stream_handler(kind, text)
        except Exception:
            # Best-effort; streaming UI must not break generation.
            pass

    def shutdown(self) -> None:
        """Shutdown the underlying executor."""
        try:
            self._executor.shutdown(wait=False, cancel_futures=True)
        except Exception:
            logger.exception("Failed to shutdown suggestion generator executor")

    def cancel_inflight(self) -> bool:
        """Cancel the current in-flight suggestion, if any."""
        with self._lock:
            fut = self._current_future
            self._generation_id += 1  # invalidate running task result
        if fut is None:
            return False
        try:
            return fut.cancel()
        except Exception:
            return False

    def render_prompt(self, state: dict[str, Any]) -> str | None:
        """Synchronously render a prompt for the given state (without sending LLM request).

        Returns the rendered prompt string, or None if rendering fails.
        This is useful for displaying the prompt in the GUI before/while sending the request.
        """
        try:
            game_state = _safe_dict(state.get("game_state"))
            scene_type = _infer_scene_type(game_state)

            knowledge_payload = _build_v04_knowledge_payload(
                self.knowledge_base, scene_type=scene_type, state=state
            )

            runtime: dict[str, Any] = {}
            with self._lock:
                # Keep reward-flow history lifecycle correct even if we don't show it on this screen.
                self._reward_flow_history.reset_if_needed(
                    scene_type=scene_type, state=state
                )
                # Keep shop-flow history lifecycle correct even if we don't show it on this screen.
                self._shop_flow_history.reset_if_needed(
                    scene_type=scene_type, state=state
                )

                # Deck summary tracking (all scenes).
                self._update_deck_summary_state_locked(
                    scene_type=scene_type, state=state
                )
                # Map summary global memory (all scenes).
                self._update_map_summary_state_locked(state=state)
                # Map summary global memory (all scenes).
                self._update_map_summary_state_locked(state=state)

                if scene_type == "COMBAT":
                    self._combat_turn_history.reset_if_turn_changed(state)
                    # Backward compatibility: older prompt blocks use this key.
                    runtime["history_commands"] = self._combat_turn_history.to_list()
                    # v0.4 unified template: Turn Memory (latest first).
                    runtime["turn_history"] = list(
                        reversed(self._combat_turn_history.to_list())
                    )

                if scene_type in ("COMBAT_REWARD", "CARD_REWARD"):
                    runtime["reward_history"] = self._reward_flow_history.to_list()

                # Shop flow memory should be available for shop sub-screens too
                # (e.g. GRID for purge/remove) as long as room_type is ShopRoom.
                gs = _safe_dict(state.get("game_state"))
                in_shop_room = (
                    str(gs.get("room_type", "")).strip().lower() == "shoproom"
                )
                if in_shop_room or scene_type in ("SHOP_ROOM", "SHOP_SCREEN"):
                    runtime["shop_history"] = self._shop_flow_history.to_list()

                runtime["deck_summary"] = self._deck_summary_to_text(self._deck_summary)
                runtime["deck_summary_needs_update"] = bool(
                    self._deck_summary_needs_update
                )
                if (
                    isinstance(self._deck_change_notes, str)
                    and self._deck_change_notes.strip()
                ):
                    runtime["deck_change_notes"] = self._deck_change_notes.strip()
                runtime["map_summary"] = self._map_summary_to_text(
                    self._build_map_summary_wrapper(state=state)
                )

                # v0.4 memory injection
                runtime["room_history"] = list(self._room_history)
                runtime["last_plan"] = self._last_plan

            prompt = self.prompt_engine.render(
                scene_type=scene_type,
                state=state,
                knowledge=knowledge_payload,
                runtime=runtime,
            )
            return prompt
        except Exception as e:
            logger.exception("Failed to render prompt for display")
            return None

    def render_deck_summary_prompt(self, state: dict[str, Any]) -> str | None:
        """Render the dedicated DECK_SUMMARY prompt for UI display."""
        try:
            if not isinstance(state, dict):
                return None
            if state.get("in_game") is not True:
                return None
            fp = _deck_fingerprint_from_state(state)
            if fp is None:
                return None
            with self._lock:
                runtime: dict[str, Any] = {
                    "deck_summary": self._deck_summary_to_text(self._deck_summary),
                }
                if (
                    isinstance(self._deck_change_notes, str)
                    and self._deck_change_notes.strip()
                ):
                    runtime["deck_change_notes"] = self._deck_change_notes.strip()
            return self.prompt_engine.render(
                scene_type="DECK_SUMMARY",
                state=state,
                knowledge={},
                runtime=runtime,
            )
        except Exception:
            return None

    def get_deck_summary(self) -> str:
        """Return the current in-memory deck_summary as human-readable text (thread-safe)."""
        with self._lock:
            return self._deck_summary_to_text(self._deck_summary)

    @staticmethod
    def _deck_summary_to_text(deck_summary: dict[str, Any] | None) -> str:
        """Render deck_summary object to a compact readable block for prompts/UI."""
        if not isinstance(deck_summary, dict):
            return ""
        summary = deck_summary.get("summary")
        key_cards = deck_summary.get("key_cards")
        archetype = deck_summary.get("archetype")
        if not isinstance(summary, str) or not summary.strip():
            return ""
        s = summary.strip()
        out_lines = [s]
        if isinstance(key_cards, list):
            cards = [
                str(x).strip()
                for x in key_cards
                if isinstance(x, str) and str(x).strip()
            ]
            if cards:
                out_lines.append("")
                out_lines.append("key_cards: " + ", ".join(cards[:5]))
        if isinstance(archetype, str) and archetype.strip():
            out_lines.append("")
            out_lines.append("archetype: " + archetype.strip())
        return "\n".join(out_lines).strip()

    @staticmethod
    def _map_summary_to_text(map_summary: dict[str, Any] | None) -> str:
        """Render a map_summary wrapper object to pretty JSON for prompt injection."""
        if not isinstance(map_summary, dict) or not map_summary:
            return ""
        try:
            return json.dumps(
                map_summary, ensure_ascii=False, indent=2, sort_keys=True
            ).strip()
        except Exception:
            return str(map_summary).strip()

    def _build_map_summary_wrapper(self, *, state: dict[str, Any]) -> dict[str, Any]:
        """Build the injected map_summary wrapper using current floor/act metadata.

        Wrapper shape:
          {"floor": <current_floor>, "act": <current_act|null>, "map_summary": {"selected_choice_summary": <dict>}}
        """
        gs = _safe_dict(state.get("game_state"))
        floor = gs.get("floor")
        act = gs.get("act")
        floor_int: int | None = floor if isinstance(floor, int) else None
        act_int: int | None = act if isinstance(act, int) else None

        selected_choice_summary: dict[str, Any] = {}
        if isinstance(self._map_selected, dict):
            scs = self._map_selected.get("selected_choice_summary")
            if isinstance(scs, dict) and scs:
                selected_choice_summary = dict(scs)

        return {
            "floor": floor_int,
            "act": act_int,
            "map_summary": {"selected_choice_summary": selected_choice_summary},
        }

    def _should_trigger(self, state: dict[str, Any]) -> tuple[bool, str]:
        if not isinstance(state, dict):
            return False, "state is not a dict"

        if state.get("ready_for_command") is not True:
            return False, "not ready_for_command"

        if state.get("in_game") is not True:
            return False, "not in_game"

        game_state = state.get("game_state")
        if not isinstance(game_state, dict):
            return False, "missing game_state"

        # Infer actual scene type (handles NONE -> COMBAT case).
        scene_type = _infer_scene_type(game_state)
        if not scene_type or scene_type == "NONE":
            # Even after inference, if it's still NONE and we can't determine the scene, skip.
            # But allow COMBAT (inferred from room_phase) to pass through.
            if scene_type != "COMBAT":
                return (
                    False,
                    f"unable to infer scene type (screen_type=NONE, room_phase={game_state.get('room_phase')})",
                )

        if (
            self.supported_screen_types is not None
            and scene_type not in self.supported_screen_types
        ):
            return False, f"unsupported scene_type: {scene_type}"

        now = time.time()
        if (
            self.min_interval_seconds > 0
            and (now - self._last_submit_ts) < self.min_interval_seconds
        ):
            return False, "rate limited by min_interval_seconds"

        # Fingerprint to avoid resubmitting identical context repeatedly.
        return True, "ok"

    def clear_intent_validation_failed(self) -> None:
        """Reset intent validation failed flag when new state arrives.

        This should be called when a fresh state is received to allow
        another intent validation attempt (prevents infinite retry loops).
        """
        with self._lock:
            self._intent_validation_failed = False

    def get_intent_validation_failed(self) -> bool:
        """Check if intent validation is currently failed (for UI status)."""
        with self._lock:
            return self._intent_validation_failed

    def request_suggestion(
        self, state: dict[str, Any]
    ) -> Future[SuggestionResultV04] | None:
        """Request an async suggestion for the given state.

        - If trigger conditions fail, returns None (no task submitted).
        - If a new request comes in, cancels the prior future (best-effort) and invalidates its result.
        """

        ok, reason = self._should_trigger(state)
        if not ok:
            logger.debug("Suggestion trigger skipped: %s", reason)
            return None

        # Deck summary gating: if deck_summary needs update and deck is present, run deck summary request first.
        try:
            game_state = _safe_dict(state.get("game_state"))
            inferred = _infer_scene_type(game_state)
            with self._lock:
                self._update_deck_summary_state_locked(scene_type=inferred, state=state)
                needs_summary = self._deck_summary_needs_update and (
                    self._deck_fingerprint is not None
                )
                inflight = self._deck_summary_future is not None and (
                    not getattr(self._deck_summary_future, "done", lambda: True)()
                )
            if needs_summary and not inflight:
                self.request_deck_summary(state)
            if needs_summary:
                # Do not generate normal suggestions while deck summary is pending/outdated.
                return None
        except Exception:
            # Best-effort gating; if something fails, fall back to normal suggestion generation.
            pass

        # Keep reward-flow history lifecycle correct even if we later skip due to intent/rate-limit.
        try:
            game_state = _safe_dict(state.get("game_state"))
            inferred = _infer_scene_type(game_state)
            with self._lock:
                self._reward_flow_history.reset_if_needed(
                    scene_type=inferred, state=state
                )
                self._shop_flow_history.reset_if_needed(
                    scene_type=inferred, state=state
                )
                self._update_deck_summary_state_locked(scene_type=inferred, state=state)
        except Exception:
            # Best-effort; history must never break suggestion generation.
            pass

        # T6: Check monster intents in COMBAT scene
        intent_ok, intent_reason = _check_intent_valid(state)
        if not intent_ok:
            logger.warning("Intent validation failed: %s", intent_reason)

            # Check if we already attempted validation recently (prevent retry loops)
            with self._lock:
                if self._intent_validation_failed:
                    logger.debug(
                        "Intent validation already failed recently, skipping retry"
                    )
                    return None
                self._intent_validation_failed = True

            # Attempt to retry STATE fetch to get a fresh state
            retry_initiated = _retry_state_fetch(max_retries=1, backoff_seconds=0.5)
            if retry_initiated:
                logger.info("STATE retry initiated; waiting for fresh state")
                # Return None to skip LLM call and wait for new state
                return None
            else:
                logger.error("Failed to initiate STATE retry for intent validation")
                # Don't retry further; return None
                return None

        game_state = _safe_dict(state.get("game_state"))
        # Infer actual scene type (handles NONE -> COMBAT case).
        scene_type = _infer_scene_type(game_state)

        with self._lock:
            # Cancel any in-flight suggestion (best-effort).
            prev = self._current_future
            self._generation_id += 1
            gen_id = self._generation_id
            self._last_submit_ts = time.time()

        # Clear any previous stream output for a fresh run (GUI can ignore if not wired).
        self._emit_stream(gen_id, "reset", "")

        if prev is not None and not prev.done():
            try:
                prev.cancel()
            except Exception:
                pass

        fut: Future[SuggestionResultV04] = self._executor.submit(
            self._run_generation, gen_id, scene_type, state
        )

        with self._lock:
            self._current_future = fut

        return fut

    def request_deck_summary(
        self, state: dict[str, Any]
    ) -> Future[DeckSummaryResult] | None:
        """Request a dedicated deck summary update for the given state.

        This does NOT generate action_list suggestions; it only updates in-memory deck_summary.
        Intended for:
        - automatic gating when deck changes
        - GUI manual button ("Summarize deck")
        """
        if not isinstance(state, dict):
            return None
        if state.get("in_game") is not True:
            return None
        game_state = _safe_dict(state.get("game_state"))
        if not game_state:
            return None
        fp = _deck_fingerprint_from_state(state)
        if fp is None:
            return None

        with self._lock:
            # Avoid duplicate concurrent summary requests.
            if (
                self._deck_summary_future is not None
                and not getattr(self._deck_summary_future, "done", lambda: True)()
            ):
                return self._deck_summary_future  # type: ignore[return-value]

            self._generation_id += 1
            gen_id = self._generation_id
            self._last_submit_ts = time.time()

        # Reset stream UI for a clean summarize run.
        self._emit_stream(gen_id, "reset", "")

        fut: Future[DeckSummaryResult] = self._executor.submit(
            self._run_deck_summary_generation, gen_id, state
        )
        with self._lock:
            self._deck_summary_future = fut  # type: ignore[assignment]
        return fut

    def _run_deck_summary_generation(
        self, gen_id: int, state: dict[str, Any]
    ) -> DeckSummaryResult:
        with self._lock:
            if gen_id != self._generation_id:
                return DeckSummaryResult(
                    deck_summary={},
                    errors=["cancelled"],
                    raw="",
                )

        plan_id = f"decksum_{uuid.uuid4().hex[:8]}"
        tr = self.trace_recorder

        raw_holder: dict[str, str] = {"raw": ""}
        content_holder: dict[str, str] = {"content": ""}

        def _on_raw_output(text: str) -> None:
            if isinstance(text, str):
                raw_holder["raw"] = text

        def _on_content_output(text: str) -> None:
            if isinstance(text, str):
                content_holder["content"] = text

        try:
            with self._lock:
                runtime: dict[str, Any] = {
                    "deck_summary": self._deck_summary_to_text(self._deck_summary),
                }
                if (
                    isinstance(self._deck_change_notes, str)
                    and self._deck_change_notes.strip()
                ):
                    runtime["deck_change_notes"] = self._deck_change_notes.strip()

            prompt = self.prompt_engine.render(
                scene_type="DECK_SUMMARY",
                state=state,
                knowledge={},
                runtime=runtime,
            )

            if tr is not None:
                tr.record_prompt_rendered(
                    prompt=prompt, scene="DECK_SUMMARY", plan_id=plan_id
                )

            llm_client = self._select_llm_client_for_scene("DECK_SUMMARY")
            llm_started = time.time()

            _ = llm_client.generate_suggestion(
                prompt,
                stream_handler=lambda kind, text: self._emit_stream(gen_id, kind, text),
                raw_output_handler=_on_raw_output,
                content_output_handler=_on_content_output,
            )

            duration_ms = int((time.time() - llm_started) * 1000)
            if tr is not None:
                cfg = getattr(llm_client, "config", None)
                provider = getattr(cfg, "provider", None) if cfg is not None else None
                model = getattr(cfg, "model", None) if cfg is not None else None
                base_url = getattr(cfg, "base_url", None) if cfg is not None else None
                tr.record_llm_output(
                    raw_text=raw_holder.get("raw", ""),
                    scene="DECK_SUMMARY",
                    plan_id=plan_id,
                    provider=str(provider) if provider is not None else None,
                    model=str(model) if model is not None else None,
                    base_url=str(base_url) if base_url is not None else None,
                    duration_ms=duration_ms,
                )
        except Exception as e:
            return DeckSummaryResult(
                deck_summary={}, errors=[str(e)], raw=raw_holder.get("raw", "")
            )

        with self._lock:
            if gen_id != self._generation_id:
                return DeckSummaryResult(
                    deck_summary={}, errors=["cancelled"], raw=raw_holder.get("raw", "")
                )

        # Prefer content output for parsing, fallback to raw.
        parsed = _parse_deck_summary_only_strict_json(content_holder.get("content", ""))
        if parsed.errors:
            parsed2 = _parse_deck_summary_only_strict_json(raw_holder.get("raw", ""))
            if (not parsed2.errors) or (len(parsed2.errors) < len(parsed.errors)):
                parsed = parsed2

        if (
            not parsed.errors
            and isinstance(parsed.deck_summary, dict)
            and parsed.deck_summary
        ):
            with self._lock:
                if gen_id == self._generation_id:
                    self._deck_summary = parsed.deck_summary
                    self._deck_summary_needs_update = False
                    self._deck_change_notes = ""
        return parsed

    def _run_generation(
        self, gen_id: int, scene_type: str, state: dict[str, Any]
    ) -> SuggestionResultV04:
        # If a newer generation was requested, ignore this result.
        with self._lock:
            if gen_id != self._generation_id:
                return SuggestionResultV04(
                    action={},
                    action_summary="",
                    reason="Cancelled due to newer state.",
                    plan="",
                    errors=["cancelled"],
                )

        plan_id = f"plan_{uuid.uuid4().hex[:8]}"
        tr = self.trace_recorder

        try:
            if tr is not None:
                tr.record_state_received(state=state, scene=scene_type, plan_id=plan_id)

            # Fail-fast: in COMBAT, require enemy knowledge for all non-gone monsters.
            # This must happen before prompt rendering / any LLM call so auto-run stops cleanly.
            if (
                scene_type == "COMBAT"
                and isinstance(self.knowledge_base, KnowledgeBase)
                and self.knowledge_base is not None
            ):
                monster_names = _combat_monster_names_for_knowledge(state)
                missing = [
                    n
                    for n in monster_names
                    if self.knowledge_base.query_enemy(n) is None
                ]
                if missing:
                    errors = [
                        f"Missing enemy knowledge for monster: {n}" for n in missing
                    ]
                    reason = (
                        "ERROR: missing enemy knowledge for monsters: "
                        + ", ".join(missing)
                    ).strip()
                    payload = {
                        "format": "action_plan_v0_5_obj",
                        "action": {},
                        "action_summary": "",
                        "reason": reason,
                        "plan": "",
                        "errors": list(errors),
                        "memory": None,
                    }
                    if tr is not None:
                        tr.record_parsed_result(
                            scene=scene_type, plan_id=plan_id, payload=payload
                        )
                    return SuggestionResultV04(
                        action={},
                        action_summary="",
                        reason=reason,
                        plan="",
                        errors=errors,
                        plan_id=plan_id,
                    )

            # T2: Select effective LLM config/client for this scene and record routing decision.
            llm_client = self._select_llm_client_for_scene(scene_type)
            if tr is not None:
                cfg = getattr(llm_client, "config", None)
                tr.record_routing_selected(
                    scene=scene_type,
                    plan_id=plan_id,
                    provider=(
                        str(getattr(cfg, "provider", None))
                        if getattr(cfg, "provider", None) is not None
                        else None
                    ),
                    model=(
                        str(getattr(cfg, "model", None))
                        if getattr(cfg, "model", None) is not None
                        else None
                    ),
                    base_url=(
                        str(getattr(cfg, "base_url", None))
                        if getattr(cfg, "base_url", None) is not None
                        else None
                    ),
                    temperature=(
                        float(getattr(cfg, "temperature", 0.0))
                        if getattr(cfg, "temperature", None) is not None
                        else None
                    ),
                    max_tokens=(
                        int(getattr(cfg, "max_tokens", 0))
                        if getattr(cfg, "max_tokens", None) is not None
                        else None
                    ),
                    timeout_seconds=(
                        float(getattr(cfg, "timeout_seconds", 0.0))
                        if getattr(cfg, "timeout_seconds", None) is not None
                        else None
                    ),
                )

            knowledge_payload = _build_v04_knowledge_payload(
                self.knowledge_base, scene_type=scene_type, state=state
            )

            runtime: dict[str, Any] = {}
            with self._lock:
                # Keep reward-flow history lifecycle correct even if we don't show it on this screen.
                self._reward_flow_history.reset_if_needed(
                    scene_type=scene_type, state=state
                )
                # Keep shop-flow history lifecycle correct even if we don't show it on this screen.
                self._shop_flow_history.reset_if_needed(
                    scene_type=scene_type, state=state
                )

                # Deck summary tracking (all scenes).
                self._update_deck_summary_state_locked(
                    scene_type=scene_type, state=state
                )

                if scene_type == "COMBAT":
                    self._combat_turn_history.reset_if_turn_changed(state)
                    runtime["history_commands"] = self._combat_turn_history.to_list()
                    # v0.4 unified template: Turn Memory (latest first).
                    runtime["turn_history"] = list(
                        reversed(self._combat_turn_history.to_list())
                    )

                if scene_type in ("COMBAT_REWARD", "CARD_REWARD"):
                    runtime["reward_history"] = self._reward_flow_history.to_list()

                gs = _safe_dict(state.get("game_state"))
                in_shop_room = (
                    str(gs.get("room_type", "")).strip().lower() == "shoproom"
                )
                if in_shop_room or scene_type in ("SHOP_ROOM", "SHOP_SCREEN"):
                    runtime["shop_history"] = self._shop_flow_history.to_list()

                runtime["deck_summary"] = self._deck_summary_to_text(self._deck_summary)
                runtime["deck_summary_needs_update"] = bool(
                    self._deck_summary_needs_update
                )
                if (
                    isinstance(self._deck_change_notes, str)
                    and self._deck_change_notes.strip()
                ):
                    runtime["deck_change_notes"] = self._deck_change_notes.strip()
                runtime["map_summary"] = self._map_summary_to_text(
                    self._build_map_summary_wrapper(state=state)
                )

                # v0.4: Room memory injection (used by template_v0.4.md)
                runtime["room_history"] = list(self._room_history)
                runtime["last_plan"] = self._last_plan

            prompt = self.prompt_engine.render(
                scene_type=scene_type,
                state=state,
                knowledge=knowledge_payload,
                runtime=runtime,
            )

            if tr is not None:
                tr.record_prompt_rendered(
                    prompt=prompt, scene=scene_type, plan_id=plan_id
                )

            logger.info(
                "LLM prompt (scene_type=%s, gen_id=%s):\n%s",
                scene_type,
                gen_id,
                prompt,
            )

            llm_started = time.time()
            raw_holder: dict[str, str] = {"raw": ""}
            content_holder: dict[str, str] = {"content": ""}

            def _on_raw_output(text: str) -> None:
                if isinstance(text, str):
                    raw_holder["raw"] = text

            def _on_content_output(text: str) -> None:
                if isinstance(text, str):
                    content_holder["content"] = text

            action, reason = llm_client.generate_suggestion(
                prompt,
                stream_handler=lambda kind, text: self._emit_stream(gen_id, kind, text),
                raw_output_handler=_on_raw_output,
                content_output_handler=_on_content_output,
            )

            duration_ms = int((time.time() - llm_started) * 1000)
            if tr is not None:
                cfg = getattr(llm_client, "config", None)
                provider = getattr(cfg, "provider", None) if cfg is not None else None
                model = getattr(cfg, "model", None) if cfg is not None else None
                base_url = getattr(cfg, "base_url", None) if cfg is not None else None
                tr.record_llm_output(
                    raw_text=raw_holder.get("raw", ""),
                    scene=scene_type,
                    plan_id=plan_id,
                    provider=str(provider) if provider is not None else None,
                    model=str(model) if model is not None else None,
                    base_url=str(base_url) if base_url is not None else None,
                    duration_ms=duration_ms,
                )
        except Exception as e:
            logger.exception("Suggestion generation failed")
            if tr is not None:
                tr.record_parsed_result(
                    scene=scene_type,
                    plan_id=plan_id,
                    payload={
                        "format": "action_plan_v0_5_obj",
                        "action": {},
                        "action_summary": "",
                        "reason": f"Suggestion generation failed: {e}",
                        "plan": "",
                        "errors": [str(e)],
                        "attempt": 1,
                    },
                )
            return SuggestionResultV04(
                action={},
                action_summary="",
                reason=f"Suggestion generation failed: {e}",
                plan="",
                errors=[str(e)],
                plan_id=plan_id,
            )

        # Final guard: if stale, ignore result.
        with self._lock:
            if gen_id != self._generation_id:
                return SuggestionResultV04(
                    action={},
                    action_summary="",
                    reason="Cancelled due to newer state.",
                    plan="",
                    errors=["cancelled"],
                    plan_id=None,
                )

        # v0.4 strict JSON parse:
        # Prefer content_text (final output) over full raw (reasoning+content).
        raw_text = raw_holder.get("raw", "")
        content_text = content_holder.get("content", "")

        parsed = _parse_action_reason_plan_strict_json(content_text or "")
        # Fallback: if content parse fails, try raw (may contain the JSON).
        if parsed.errors:
            fallback = _parse_action_reason_plan_strict_json(raw_text or "")
            # Use fallback only if it reduces errors (or succeeds).
            if (not fallback.errors) or (len(fallback.errors) < len(parsed.errors)):
                parsed = fallback

        # If strict parse fails, keep a helpful reason (use v0.2 reason if present).
        if parsed.errors:
            fallback_reason = (reason or "").strip()
            if fallback_reason and not parsed.reason:
                parsed = SuggestionResultV04(
                    action=parsed.action,
                    action_summary=parsed.action_summary,
                    reason=fallback_reason,
                    plan=parsed.plan,
                    errors=parsed.errors,
                    memory=parsed.memory,
                    plan_id=plan_id,
                )

        # Validate action objects against available_commands (case-insensitive) and per-type schema.
        available = _safe_list(state.get("available_commands"))
        allowed = {_norm_command_token(x) for x in available if isinstance(x, str)}
        validation_errors: list[str] = []
        action_obj = dict(parsed.action) if isinstance(parsed.action, dict) else {}
        if not action_obj:
            validation_errors.append("action must be a non-empty object")
        else:
            errs = _validate_action_obj(
                action=action_obj,
                scene_type=scene_type,
                state=state,
                allowed_verbs=allowed,
            )
            if errs:
                validation_errors.extend([f"action: {e}" for e in errs])

        combined_errors = list(parsed.errors) + list(validation_errors)

        def _should_retry_targeting_error(
            *, scene: str, action: dict[str, Any], errors: list[str]
        ) -> bool:
            st = str(scene or "").strip().upper()
            t = _action_obj_type(action)
            if t == "PLAY":
                if st != "COMBAT":
                    return False
                # Narrow scope: only retry when the specific has_target/target_index rule is violated.
                needle = "has_target=false"
                return any(isinstance(e, str) and needle in e for e in errors)
            if t == "POTION":
                # All scenes: retry only for requires_target vs target_index mismatch.
                return any(
                    isinstance(e, str)
                    and ("requires_target=false" in e or "requires_target=true" in e)
                    for e in errors
                )
            return False

        def _build_correction_block(*, error_message_obj: dict[str, Any]) -> str:
            # Append-only patch block; must be explicit about strict JSON.
            err_json = _pretty_json_text(error_message_obj, max_chars=6000)
            return (
                "\n\n=== CORRECTION REQUIRED (Your previous output contained an error, please fix it) ===\n\n"
                "In your previous JSON response, the action field was invalid and could not be executed.\n"
                "Please read the error message below and fix it in your next reply.\n\n"
                "[ErrorMessageJSON]\n"
                f"{err_json}\n\n"
                "Correction requirements (MANDATORY):\n"
                "1) Your next reply must be a single JSON object—do NOT output any explanations, text, or markdown/code blocks.\n"
                '2) The top-level keys must be exactly: "action", "action_summary", "reason", "plan" (no more, no less).\n'
                "3) Only fix the validity of the action; keep the reason/plan the same unless necessary.\n"
                "4) For type=PLAY: target_index must be omitted if the card's has_target=false in state.\n"
                "   For type=POTION: target_index must be omitted if the potion's requires_target=false; must be included if requires_target=true.\n"
                '5) If you cannot provide a valid action, output action={"type":"WAIT"} and explain the reason in the reason field.\n\n'
                "Now provide the corrected strict JSON:\n"
            )

        # If eligible, do a single correction retry (attempt 2) on the SAME state/prompt.
        retry_used = False
        should_retry = _should_retry_targeting_error(
            scene=scene_type, action=action_obj, errors=combined_errors
        )
        if should_retry:
            retry_used = True
            try:
                # Trace: record attempt1 parsed payload (includes errors + previous_action_object).
                if tr is not None:
                    tr.record_parsed_result(
                        scene=scene_type,
                        plan_id=plan_id,
                        payload={
                            "format": parsed.format,
                            "action": (
                                dict(action_obj) if isinstance(action_obj, dict) else {}
                            ),
                            "action_summary": parsed.action_summary,
                            "reason": parsed.reason,
                            "plan": parsed.plan,
                            "errors": list(combined_errors),
                            "memory": (
                                dict(parsed.memory)
                                if isinstance(parsed.memory, dict)
                                else None
                            ),
                            "attempt": 1,
                        },
                    )

                t = _action_obj_type(action_obj)
                fix_instructions: list[str] = [
                    "The output must be strict JSON with exactly these top-level keys: action, action_summary, reason, plan.",
                    "Please only modify the action field to fix the error; the reason/plan can remain unchanged.",
                ]
                if t == "POTION":
                    fix_instructions.append(
                        "To fix this error: remove an invalid target_index when requires_target=false, "
                        "or include target_index when requires_target=true."
                    )
                else:
                    fix_instructions.append(
                        "To fix this error: remove the invalid target_index, or instead use a card that actually requires a target."
                    )

                err_obj: dict[str, Any] = {
                    "error_code": "ACTION_VALIDATION_ERROR",
                    "scene": scene_type,
                    "errors": [e for e in combined_errors if isinstance(e, str) and e],
                    "previous_action_object": dict(action_obj),
                    "fix_instructions": fix_instructions,
                }
                corrected_prompt = prompt + _build_correction_block(
                    error_message_obj=err_obj
                )

                # Reset stream UI for retry attempt so users don't confuse attempt1 thinking with attempt2.
                self._emit_stream(gen_id, "reset", "")

                if tr is not None:
                    tr.record_prompt_rendered(
                        prompt=corrected_prompt, scene=scene_type, plan_id=plan_id
                    )

                raw2: dict[str, str] = {"raw": ""}
                content2: dict[str, str] = {"content": ""}

                def _on_raw2(text: str) -> None:
                    if isinstance(text, str):
                        raw2["raw"] = text

                def _on_content2(text: str) -> None:
                    if isinstance(text, str):
                        content2["content"] = text

                llm2_started = time.time()
                _a2, _r2 = llm_client.generate_suggestion(
                    corrected_prompt,
                    stream_handler=lambda kind, text: self._emit_stream(
                        gen_id, kind, text
                    ),
                    raw_output_handler=_on_raw2,
                    content_output_handler=_on_content2,
                )

                duration2_ms = int((time.time() - llm2_started) * 1000)
                if tr is not None:
                    cfg = getattr(llm_client, "config", None)
                    provider = (
                        getattr(cfg, "provider", None) if cfg is not None else None
                    )
                    model = getattr(cfg, "model", None) if cfg is not None else None
                    base_url = (
                        getattr(cfg, "base_url", None) if cfg is not None else None
                    )
                    tr.record_llm_output(
                        raw_text=raw2.get("raw", ""),
                        scene=scene_type,
                        plan_id=plan_id,
                        provider=str(provider) if provider is not None else None,
                        model=str(model) if model is not None else None,
                        base_url=str(base_url) if base_url is not None else None,
                        duration_ms=duration2_ms,
                    )

                # Re-parse + re-validate attempt2.
                raw2_text = raw2.get("raw", "")
                content2_text = content2.get("content", "")
                parsed2 = _parse_action_reason_plan_strict_json(content2_text or "")
                if parsed2.errors:
                    fb2 = _parse_action_reason_plan_strict_json(raw2_text or "")
                    if (not fb2.errors) or (len(fb2.errors) < len(parsed2.errors)):
                        parsed2 = fb2

                # If strict parse fails, keep attempt2 reason if present.
                if parsed2.errors:
                    fr2 = (str(_r2 or "")).strip()
                    if fr2 and not parsed2.reason:
                        parsed2 = SuggestionResultV04(
                            action=parsed2.action,
                            action_summary=parsed2.action_summary,
                            reason=fr2,
                            plan=parsed2.plan,
                            errors=parsed2.errors,
                            memory=parsed2.memory,
                            plan_id=plan_id,
                        )

                action2 = (
                    dict(parsed2.action) if isinstance(parsed2.action, dict) else {}
                )
                v2: list[str] = []
                if not action2:
                    v2.append("action must be a non-empty object")
                else:
                    errs2 = _validate_action_obj(
                        action=action2,
                        scene_type=scene_type,
                        state=state,
                        allowed_verbs=allowed,
                    )
                    if errs2:
                        v2.extend([f"action: {e}" for e in errs2])

                if v2:
                    parsed = SuggestionResultV04(
                        action={},
                        action_summary=parsed2.action_summary,
                        reason=parsed2.reason,
                        plan=parsed2.plan,
                        errors=(list(parsed2.errors) + v2),
                        memory=parsed2.memory,
                        plan_id=plan_id,
                    )
                else:
                    out2 = dict(action2)
                    out2["type"] = _action_obj_type(out2)
                    parsed = SuggestionResultV04(
                        action=out2,
                        action_summary=parsed2.action_summary,
                        reason=parsed2.reason,
                        plan=parsed2.plan,
                        errors=list(parsed2.errors),
                        memory=parsed2.memory,
                        plan_id=plan_id,
                    )
            except Exception:
                # Best-effort: if retry path fails, fall through to normal error handling.
                retry_used = False

        if not retry_used:
            # No retry happened: finalize attempt1 result.
            if combined_errors:
                parsed = SuggestionResultV04(
                    action={},
                    action_summary=parsed.action_summary,
                    reason=parsed.reason,
                    plan=parsed.plan,
                    errors=combined_errors,
                    memory=parsed.memory,
                    plan_id=plan_id,
                )
            else:
                out = dict(action_obj)
                out["type"] = _action_obj_type(out)
                parsed = SuggestionResultV04(
                    action=out,
                    action_summary=parsed.action_summary,
                    reason=parsed.reason,
                    plan=parsed.plan,
                    errors=list(parsed.errors),
                    memory=parsed.memory,
                    plan_id=plan_id,
                )

        if tr is not None:
            tr.record_parsed_result(
                scene=scene_type,
                plan_id=plan_id,
                payload={
                    "format": parsed.format,
                    "action": (
                        dict(parsed.action) if isinstance(parsed.action, dict) else {}
                    ),
                    "action_summary": parsed.action_summary,
                    "reason": parsed.reason,
                    "plan": parsed.plan,
                    "errors": list(parsed.errors),
                    "memory": (
                        dict(parsed.memory) if isinstance(parsed.memory, dict) else None
                    ),
                    "attempt": 2 if retry_used else 1,
                },
            )

        # Write back deck_summary memory if requested and provided.
        if isinstance(parsed.memory, dict) and (not parsed.errors):
            ds = parsed.memory.get("deck_summary")
            # Accept the new strict shape (object) if present.
            if isinstance(ds, dict):
                # Manual validation (do NOT call the string-based parser here).
                summary = ds.get("summary")
                key_cards = ds.get("key_cards")
                ok = (
                    isinstance(summary, str)
                    and summary.strip()
                    and isinstance(key_cards, list)
                )
                if ok:
                    cleaned_cards = [
                        str(x).strip()
                        for x in key_cards
                        if isinstance(x, str) and str(x).strip()
                    ][:5]
                    with self._lock:
                        if (
                            gen_id == self._generation_id
                            and self._deck_summary_needs_update
                        ):
                            self._deck_summary = {
                                "summary": summary.strip(),
                                "key_cards": cleaned_cards,
                            }
                            self._deck_summary_needs_update = False
                            self._deck_change_notes = ""

            # Backward compatibility: older models may still emit a string.
            if isinstance(ds, str) and ds.strip():
                with self._lock:
                    if (
                        gen_id == self._generation_id
                        and self._deck_summary_needs_update
                    ):
                        self._deck_summary = {"summary": ds.strip(), "key_cards": []}
                        self._deck_summary_needs_update = False
                        self._deck_change_notes = ""

        # Record COMBAT-only per-turn suggestion history (same turn).
        if scene_type == "COMBAT" and parsed.action and (not parsed.errors):
            with self._lock:
                # Guard again in case generation id changed after validation.
                if gen_id == self._generation_id:
                    self._combat_turn_history.reset_if_turn_changed(state)
                    self._combat_turn_history.append_suggestion(
                        _action_obj_to_display(parsed.action),
                        parsed.reason,
                        parsed.action_summary,
                        state,
                    )

        # Record reward-flow rolling history (across COMBAT_REWARD <-> CARD_REWARD).
        if (
            scene_type in ("COMBAT_REWARD", "CARD_REWARD")
            and parsed.action
            and (not parsed.errors)
        ):
            with self._lock:
                if gen_id == self._generation_id:
                    self._reward_flow_history.reset_if_needed(
                        scene_type=scene_type, state=state
                    )
                    self._reward_flow_history.append_suggestion(
                        _action_obj_to_display(parsed.action), parsed.reason
                    )

        # Record shop-flow rolling history (across SHOP_ROOM <-> SHOP_SCREEN).
        if (
            (
                scene_type in ("SHOP_ROOM", "SHOP_SCREEN")
                or str(_safe_dict(state.get("game_state")).get("room_type", ""))
                .strip()
                .lower()
                == "shoproom"
            )
            and parsed.action
            and (not parsed.errors)
        ):
            with self._lock:
                if gen_id == self._generation_id:
                    self._shop_flow_history.reset_if_needed(
                        scene_type=scene_type, state=state
                    )
                    self._shop_flow_history.append_suggestion(
                        scene=scene_type,
                        actions=[_action_obj_to_display(parsed.action)],
                        reason=parsed.reason,
                    )

        # MAP: after choosing a path, write back selected path details into map_summary global memory.
        if scene_type == "MAP" and parsed.action and (not parsed.errors):
            if _action_obj_type(parsed.action) == "CHOOSE":
                with self._lock:
                    if gen_id == self._generation_id:
                        # Ensure we computed map summary for this MAP snapshot.
                        self._update_map_summary_state_locked(state=state)
                        self._update_map_selected_locked(
                            state=state, action=dict(parsed.action)
                        )

        logger.info(
            "LLM suggestion result (scene_type=%s, gen_id=%s): has_action=%s errors=%d",
            scene_type,
            gen_id,
            bool(parsed.action),
            len(parsed.errors),
        )

        # v0.4: persist last_plan + append room_history on success
        if parsed.action and (not parsed.errors):
            with self._lock:
                if gen_id == self._generation_id:
                    gs = _safe_dict(state.get("game_state"))
                    room_key = (
                        gs.get("floor"),
                        gs.get("room_type"),
                        gs.get("room_phase"),
                    )
                    if self._room_key is None or room_key != self._room_key:
                        self._room_key = room_key
                        self._room_history.clear()
                    entry = {
                        "scene": scene_type,
                        "action": dict(parsed.action),
                        "action_summary": parsed.action_summary,
                        "reason": parsed.reason,
                        "plan": parsed.plan,
                    }
                    self._room_history.appendleft(entry)
                    while len(self._room_history) > int(self._room_history_max_entries):
                        self._room_history.pop()
                    self._last_plan = parsed.plan or ""

        return parsed

    def _update_deck_summary_state_locked(
        self, *, scene_type: str, state: dict[str, Any]
    ) -> None:
        """Update deck summary state from a new observed state (lock must be held)."""
        # Only meaningful when we can see a deck.
        fp = _deck_fingerprint_from_state(state)
        if fp is None:
            return

        # If no summary exists (startup), we need one.
        if not (
            isinstance(self._deck_summary, dict)
            and isinstance(self._deck_summary.get("summary"), str)
            and str(self._deck_summary.get("summary")).strip()
        ):
            self._deck_summary_needs_update = True

        if self._deck_fingerprint is None:
            self._deck_fingerprint = fp
            if self._deck_summary_needs_update and not self._deck_change_notes:
                self._deck_change_notes = _format_deck_change_notes(None, fp)
            return

        if fp != self._deck_fingerprint:
            self._deck_change_notes = _format_deck_change_notes(
                self._deck_fingerprint, fp
            )
            self._deck_summary_needs_update = True
            # Update to latest fingerprint so subsequent diffs are incremental.
            self._deck_fingerprint = fp

    def _update_map_summary_state_locked(self, *, state: dict[str, Any]) -> None:
        """Recompute cached map_summary only when we are on MAP (lock must be held)."""
        gs = _safe_dict(state.get("game_state"))
        scene_type = _infer_scene_type(gs)
        if scene_type != "MAP":
            return

        # Only MAP screen states reliably include map + next_nodes; compute here and cache.
        try:
            summary_obj = build_map_summary(gs)
        except Exception as e:
            summary_obj = {
                "map_summary": {
                    "choices": {},
                    "global_warnings": [
                        f"FAILED to compute map_summary: {type(e).__name__}: {e}"
                    ],
                }
            }

        # Store the raw summary output (as returned by build_map_summary).
        self._map_summary_obj = (
            summary_obj if isinstance(summary_obj, dict) else {"map_summary": {}}
        )
        # New MAP snapshot invalidates any prior selected-path info until we choose again.
        self._map_selected = None

    def _update_map_selected_locked(
        self, *, state: dict[str, Any], action: dict[str, Any]
    ) -> None:
        """After a MAP CHOOSE action, write back selected path info into global memory (lock must be held)."""
        gs = _safe_dict(state.get("game_state"))
        scene_type = _infer_scene_type(gs)
        if scene_type != "MAP":
            return

        # Ensure we have a computed summary for this MAP snapshot.
        if not (isinstance(self._map_summary_obj, dict) and self._map_summary_obj):
            self._update_map_summary_state_locked(state=state)

        choice: str | None = None
        if isinstance(action.get("choice_index"), int):
            idx = int(action.get("choice_index"))
            cl = _safe_list(gs.get("choice_list"))
            if 0 <= idx < len(cl) and isinstance(cl[idx], str) and str(cl[idx]).strip():
                choice = str(cl[idx]).strip()
        cn = action.get("choice_name")
        if choice is None and isinstance(cn, str) and cn.strip():
            choice = cn.strip()

        if choice is None:
            self._map_selected = {"selected_choice_summary": {}}
            return

        ms = self._map_summary_obj if isinstance(self._map_summary_obj, dict) else {}
        ms2 = _safe_dict(ms.get("map_summary"))
        choices = _safe_dict(ms2.get("choices"))
        choice_summary = (
            choices.get(choice) if isinstance(choices.get(choice), dict) else {}
        )

        if isinstance(choice_summary, dict):
            consumed = _consume_map_selected_choice_summary(
                game_state=gs, choice_summary=choice_summary
            )
        else:
            consumed = {}
        self._map_selected = {"selected_choice_summary": consumed}


__all__ = ["SuggestionGenerator"]
