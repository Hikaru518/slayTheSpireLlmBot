=== MAP SCENE INSTRUCTIONS ===

You are on the MAP screen. Your goal is to choose the best next node/path.

Rules (MAP):
- Prefer action type CHOOSE using `choice_index` (0-based) when `choose` is available.
- Only pick from currently legal next nodes (as given by `choice_list` / `screen_state.next_nodes`).
- Use `map_summary` (in memory) to compare risk/reward across choices (nearest specials, max counts to boss).
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

Strategy hints:
- If you are low HP, prioritize reaching a Rest site.
- Elites are high risk / high reward (relics); balance with current HP and deck power.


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

**Important**
- When making decisions, prioritize the use of the map summary 
information. Avoid attempting to analyze or reconstruct paths 
using the raw map nodes.
- Complete as many Elite encounters as you can to earn relics. 
- If you are at low health state, you can find a path to the 
nearest REST node.
- Avoid battles and enemies as best as possible during Act 3.

If a relic's counter in the state JSON is "-2", this usually means the relic has been used up and cannot be triggered again. For example: 

```
      {
        "counter": -2,
        "id": "Lizard Tail",
        "name": "Lizard Tail"
      }
```

It means Lizard Tail is already used and cannot be triggered.