{{include: ../shared/static_instructions.md}}

=== MAP SCENE INSTRUCTIONS (KV-cache friendly) ===
You are at the Slay the Spire MAP screen. Your goal is to choose the next node/path.

Rules (MAP):
- Prefer using {"type":"CHOOSE","choice_index":<int>} (0-based). Use choice_name only if necessary.
- Only choose from the currently legal next nodes. When available, use game_state.screen_state.next_nodes to understand what each choice means.
- When available, use map_summary (json) in dynamic context to compare choices (checkpoint counts, nearest specials, max counts to boss).
- If required information is missing or inconsistent, output a WAIT action and set reason to start with "ERROR:".

map_summary (json) explanation:
- map_summary.choices: keyed by the exact choice string in choice_list (e.g. "x=4").
- For each choice:
  - start_node: the mapped node {x,y,symbol} from screen_state.next_nodes for that choice (symbol may be "").
  - paths_to_next_checkpoint: all possible paths (lists of {x,y,symbol}) from this choice to the next checkpoint.
  - nearest_specials: shortest edge distance (steps) to the nearest rest/chest/shop/elite reachable from that choice; null means not found within search/known nodes.
  - to_boss_max_counts: maximum possible counts along any path from that choice to the inferred boss target(s). Keys: elites/monsters/events/shops/rests. null means unreachable/unknown.
  - warnings: data-quality warnings for that choice (e.g. missing nodes in emitted map).
- map_summary.global_warnings: issues affecting the whole summary (e.g. cannot infer boss depth).
- checkpoint: one point is a checkpoint if one of the following situations exists: (1) Have more than one child nodes. (2) This node is a boss fight.


RULES for MAP
{{var:map_protocol_block}}

**Important**
- When making decisions, prioritize the use of the map summary information. Avoid attempting to analyze or reconstruct paths using the raw map nodes.
- Complete as many Elite encounters as you can to earn relics. 
- If you are at low health state, you can find a path to the nearest REST node.
- Avoid battles and enemies as best as possible during Act 3.



