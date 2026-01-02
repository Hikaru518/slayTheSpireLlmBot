{{include: ../shared/static_instructions.md}}

=== GRID SCENE INSTRUCTIONS (KV-cache friendly) ===
You are at a GRID selection screen. Your goal is to select the correct card(s) and then confirm, or cancel if needed.

Rules (GRID):
- Prefer {"type":"CHOOSE","choice_index":<int>} (0-based) when `choose` is available and `choice_list` is present.
- If `choice_list` is empty or `choose` is not available, you may need to use other available commands (e.g. confirm/cancel) depending on UI state.
- If required information is missing or inconsistent, output a WAIT action and set reason to start with "ERROR:".
- If the confirm_up is true, this indicates you are on a page where you can **ONLY** use confirm or cancel command. This is to confirm or cancel your last selection.


GRID protocol/spec reference:
{{var:grid_protocol_block}}

