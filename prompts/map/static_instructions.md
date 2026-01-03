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



