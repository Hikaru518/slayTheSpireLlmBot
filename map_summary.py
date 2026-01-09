"""map_summary.py

Compute compact, robust MAP pathing summaries from CommunicationMod game_state.

This module is production code and MUST NOT depend on anything under `tmp/`.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Callable, Deque, Dict, Optional, Set, Tuple

Coord = Tuple[int, int]  # (x, y)

_MAX_PATHS_PER_CHOICE_DEFAULT = 50
_MAX_DEPTH_DEFAULT = 50


@dataclass(frozen=True)
class Node:
    x: int
    y: int
    symbol: str
    children: Tuple[Coord, ...]


def _safe_dict(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _safe_list(v: Any) -> list[Any]:
    return v if isinstance(v, list) else []


def _build_graph(game_state: dict[str, Any]) -> Dict[Coord, Node]:
    graph: Dict[Coord, Node] = {}
    for raw in _safe_list(game_state.get("map")):
        if not isinstance(raw, dict):
            continue
        try:
            x = int(raw.get("x"))
            y = int(raw.get("y"))
        except Exception:
            continue
        symbol = str(raw.get("symbol", "") or "")
        children_raw = _safe_list(raw.get("children"))
        children: list[Coord] = []
        for c in children_raw:
            if not isinstance(c, dict):
                continue
            try:
                cx = int(c.get("x"))
                cy = int(c.get("y"))
            except Exception:
                continue
            children.append((cx, cy))
        graph[(x, y)] = Node(x=x, y=y, symbol=symbol, children=tuple(children))
    return graph


def _boss_ready_depth(game_state: dict[str, Any]) -> Optional[int]:
    """Best-effort mirror of ChoiceScreenUtils.bossNodeAvailable()."""
    try:
        act = int(game_state.get("act"))
    except Exception:
        return None
    return 2 if act == 4 else 14


def _infer_boss_targets(graph: Dict[Coord, Node], boss_ready_y: Optional[int]) -> Set[Coord]:
    if boss_ready_y is None:
        return set()
    targets: Set[Coord] = set()
    for (x, y), node in graph.items():
        if y == boss_ready_y:
            targets.update(node.children)
    return targets


def _choice_to_start_node(
    game_state: dict[str, Any], choice: str
) -> Tuple[Optional[dict[str, Any]], list[str]]:
    """Map a MAP choice string to a start node object {x,y,symbol} using screen_state.next_nodes."""
    warnings: list[str] = []
    if not isinstance(choice, str) or not choice.strip():
        return None, ["choice is empty or non-string"]

    c = choice.strip().lower()
    if c == "boss":
        # Boss selection is not a normal map node.
        return None, []

    if not c.startswith("x="):
        return None, [f"unsupported choice format: {choice!r}"]

    try:
        x = int(c.split("=", 1)[1])
    except Exception:
        return None, [f"could not parse x from choice: {choice!r}"]

    screen_state = _safe_dict(game_state.get("screen_state"))
    next_nodes = _safe_list(screen_state.get("next_nodes"))
    matches = []
    for n in next_nodes:
        if not isinstance(n, dict):
            continue
        try:
            nx = int(n.get("x"))
        except Exception:
            continue
        if nx == x:
            matches.append(n)

    if len(matches) != 1:
        warnings.append(
            f"could not map choice {choice!r} to a unique node in screen_state.next_nodes (matches={len(matches)})"
        )
        return None, warnings

    n = matches[0]
    try:
        y = int(n.get("y"))
    except Exception:
        warnings.append(f"mapped choice {choice!r} but node is missing y")
        return None, warnings

    sym = str(n.get("symbol", "") or "")
    return {"x": x, "y": y, "symbol": sym}, warnings


def _is_checkpoint(coord: Coord, graph: Dict[Coord, Node], *, boss_targets: Set[Coord]) -> bool:
    """Checkpoint definition:

    A coord is a checkpoint if either:
    - it is a boss fight (represented via inferred boss target coords), OR
    - it is a branching node (has >1 children).
    """
    if coord in boss_targets:
        return True
    node = graph.get(coord)
    if node is None:
        return False
    return len(node.children) > 1


def _coord_to_obj(coord: Coord, graph: Dict[Coord, Node]) -> dict[str, Any]:
    node = graph.get(coord)
    if node is None:
        return {"x": coord[0], "y": coord[1], "symbol": ""}
    return {"x": node.x, "y": node.y, "symbol": node.symbol}


def _paths_to_next_checkpoint(
    start: Coord,
    graph: Dict[Coord, Node],
    *,
    boss_targets: Set[Coord],
    max_paths: int,
    max_depth: int,
) -> Tuple[list[list[Coord]], list[str]]:
    """Enumerate ALL paths from start to the next checkpoint on each route.

    We stop a branch as soon as it reaches the first checkpoint node on that route.
    Caps are enforced to keep output bounded.
    """
    warnings: list[str] = []

    out: list[list[Coord]] = []
    stack: list[tuple[Coord, list[Coord], Set[Coord]]] = [(start, [start], {start})]
    truncated = False

    while stack:
        curr, path, seen = stack.pop()

        if len(out) >= max_paths:
            truncated = True
            break
        if len(path) > max_depth:
            truncated = True
            continue

        # Reaching a checkpoint (not counting the start handled above) ends this route.
        if curr != start and _is_checkpoint(curr, graph, boss_targets=boss_targets):
            out.append(path)
            continue

        node = graph.get(curr)
        if node is None:
            # Missing nodes (common due to "only nodes with edges emitted") can't be expanded.
            continue

        for child in node.children:
            if child in seen:
                # Defensive cycle guard (map should be a DAG but stay safe).
                warnings.append(f"cycle detected on edge {curr}->{child}; skipping")
                continue
            stack.append((child, path + [child], seen | {child}))

    if truncated:
        warnings.append(
            f"paths_to_next_checkpoint truncated (max_paths={max_paths}, max_depth={max_depth})"
        )

    return out, warnings


def _nearest_specials(
    start: Coord,
    graph: Dict[Coord, Node],
    *,
    max_depth: int,
) -> Tuple[dict[str, Optional[int]], list[str]]:
    """BFS shortest edge distances from start to special nodes."""
    warnings: list[str] = []
    targets = {"rest": "R", "chest": "T", "shop": "$", "elite": "E"}
    dist: dict[str, Optional[int]] = {k: None for k in targets.keys()}

    # IMPORTANT semantics:
    # - On the MAP screen, a choice corresponds to the *next* room you will enter.
    # - We want distances in "rooms from current position before moving", so the chosen node
    #   itself is distance=1 (not 0). This makes MAP-time summary differ from persisted memory
    #   (which is shifted to "from_next_step" after the move).
    q: Deque[Tuple[Coord, int]] = deque([(start, 1)])
    seen: Set[Coord] = {start}
    missing_warned: Set[Coord] = set()

    while q:
        coord, d = q.popleft()
        if d > max_depth:
            warnings.append(f"reached max_depth={max_depth}; stopping search")
            break

        node = graph.get(coord)
        if node is None:
            if coord not in missing_warned:
                missing_warned.add(coord)
                warnings.append(
                    f"missing node in game_state.map for coord {coord}; cannot expand further from here"
                )
            continue

        for name, sym in targets.items():
            if dist[name] is None and node.symbol == sym:
                dist[name] = d

        if all(v is not None for v in dist.values()):
            break

        for child in node.children:
            if child in seen:
                continue
            seen.add(child)
            q.append((child, d + 1))

    return dist, warnings


def _max_count_to_boss(
    start: Coord,
    graph: Dict[Coord, Node],
    boss_targets: Set[Coord],
    *,
    is_counted: Callable[[str], bool],
) -> Tuple[Optional[int], list[str]]:
    """Maximize count along any path start -> ... -> boss_target (inclusive)."""
    warnings: list[str] = []
    memo: dict[Coord, Optional[int]] = {}
    state: dict[Coord, int] = {}  # 0/absent=unseen, 1=visiting, 2=done
    missing_warned: Set[Coord] = set()

    def dp(u: Coord) -> Optional[int]:
        st = state.get(u, 0)
        if st == 2:
            return memo.get(u)
        if st == 1:
            warnings.append(f"cycle detected in boss-path DP at {u}; treating as unreachable")
            return None

        state[u] = 1
        node = graph.get(u)
        sym = node.symbol if node is not None else ""
        add_u = 1 if is_counted(sym) else 0

        if u in boss_targets:
            res: Optional[int] = add_u
            memo[u] = res
            state[u] = 2
            return res

        if node is None:
            if u not in missing_warned:
                missing_warned.add(u)
                warnings.append(f"missing node in game_state.map for coord {u}; cannot continue to boss from here")
            memo[u] = None
            state[u] = 2
            return None

        best_child: Optional[int] = None
        for v in node.children:
            cand = dp(v)
            if cand is None:
                continue
            if best_child is None or cand > best_child:
                best_child = cand

        res = (add_u + best_child) if best_child is not None else None
        memo[u] = res
        state[u] = 2
        return res

    return dp(start), warnings


def build_map_summary(game_state: dict[str, Any]) -> dict[str, Any]:
    """Build a compact JSON-friendly MAP summary for the LLM prompt dynamic context."""
    game_state = _safe_dict(game_state)
    graph = _build_graph(game_state)
    boss_ready_y = _boss_ready_depth(game_state)
    boss_targets = _infer_boss_targets(graph, boss_ready_y)

    global_warnings: list[str] = []
    if boss_ready_y is None:
        global_warnings.append("could not infer boss-ready depth (unknown act)")
    elif not boss_targets:
        global_warnings.append(
            f"could not infer boss targets at boss-ready depth y={boss_ready_y} (map may be incomplete)"
        )

    choice_list = [str(c) for c in _safe_list(game_state.get("choice_list"))]

    choices_out: dict[str, Any] = {}
    for choice in choice_list:
        start_node_obj, w = _choice_to_start_node(game_state, choice)
        per_warnings: list[str] = list(w)

        # Defaults for unmappable choices.
        paths_to_next_checkpoint: list[list[dict[str, Any]]] = []
        nearest = {"rest": None, "chest": None, "shop": None, "elite": None}
        to_boss = {"elites": None, "monsters": None, "events": None, "shops": None, "rests": None}

        if choice.strip().lower() == "boss":
            # Boss is a valid choice but not a MapRoomNode; treat as terminal.
            to_boss = {"elites": 0, "monsters": 0, "events": 0, "shops": 0, "rests": 0}
        elif isinstance(start_node_obj, dict):
            start_coord = (int(start_node_obj["x"]), int(start_node_obj["y"]))

            raw_paths, wp = _paths_to_next_checkpoint(
                start_coord,
                graph,
                boss_targets=boss_targets,
                max_paths=_MAX_PATHS_PER_CHOICE_DEFAULT,
                max_depth=_MAX_DEPTH_DEFAULT,
            )
            paths_to_next_checkpoint = [
                [_coord_to_obj(c, graph) for c in path] for path in raw_paths
            ]
            per_warnings.extend(wp)

            dist, w2 = _nearest_specials(start_coord, graph, max_depth=200)
            nearest = dist
            per_warnings.extend(w2)

            # Max counts to boss targets (if boss_targets is empty, these will mostly be None).
            elites, we = _max_count_to_boss(
                start_coord, graph, boss_targets, is_counted=lambda s: s == "E"
            )
            monsters, wm = _max_count_to_boss(
                start_coord, graph, boss_targets, is_counted=lambda s: s == "M"
            )
            events, wq = _max_count_to_boss(
                start_coord, graph, boss_targets, is_counted=lambda s: s == "?"
            )
            shops, ws = _max_count_to_boss(
                start_coord, graph, boss_targets, is_counted=lambda s: s == "$"
            )
            rests, wr = _max_count_to_boss(
                start_coord, graph, boss_targets, is_counted=lambda s: s == "R"
            )
            to_boss = {
                "elites": elites,
                "monsters": monsters,
                "events": events,
                "shops": shops,
                "rests": rests,
            }
            per_warnings.extend([*we, *wm, *wq, *ws, *wr])
        else:
            if choice.strip().lower() != "boss":
                per_warnings.append("paths_to_next_checkpoint unavailable: start node mapping failed")

        # Bound warnings to avoid prompt bloat.
        if len(per_warnings) > 8:
            per_warnings = per_warnings[:8] + [f"({len(per_warnings) - 8} more warnings truncated)"]

        choices_out[choice] = {
            "start_node": start_node_obj,
            "paths_to_next_checkpoint": paths_to_next_checkpoint,
            "nearest_specials": nearest,
            "to_boss_max_counts": to_boss,
            "warnings": per_warnings,
        }

    return {"map_summary": {"choices": choices_out, "global_warnings": global_warnings}}


__all__ = ["build_map_summary"]

