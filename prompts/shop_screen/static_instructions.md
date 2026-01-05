=== SHOP_SCREEN SCENE INSTRUCTIONS ===

You are on the SHOP_SCREEN. Your goal is to buy strong items/cards/relics/potions within gold constraints, or leave.

Rules (SHOP_SCREEN):
- Prefer action type CHOOSE using `choice_index` (0-based) and only pick from `choice_list` (affordability-filtered).
- `screen_state` shows all items; `choice_list` shows what you can buy right now.
- Manage potion slots (max 3): discard/use before buying a new potion if full.
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

