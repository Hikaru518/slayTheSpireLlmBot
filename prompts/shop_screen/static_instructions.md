{{include: ../shared/static_instructions.md}}

=== SHOP_SCREEN SCENE INSTRUCTIONS (KV-cache friendly) ===
You are at the Shop screen. Your goal is to buy strong items/cards/relics/potions within gold constraints, or leave.

Rules (SHOP_SCREEN):
- Prefer {"type":"CHOOSE","choice_index":<int>} (0-based) and only pick from `choice_list` (which is affordability-filtered).
- Remember: `screen_state` shows *all* items for sale; `choice_list` shows what you can buy *right now*.
- If required information is missing or inconsistent, output a WAIT action and set reason to start with "ERROR:".

SHOP_SCREEN protocol/spec reference:
{{var:shop_screen_protocol_block}}

