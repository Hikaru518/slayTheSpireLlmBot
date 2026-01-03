=== HAND_SELECT SCENE INSTRUCTIONS ===

You are in a HAND_SELECT screen. Your goal is to select the required card(s) from hand as requested by the game UI.

Rules (HAND_SELECT):
- Prefer CHOOSE using `choice_index` (0-based) when `choose` is available and `choice_list` is present.
- If a confirmation step exists, use CONFIRM/CANCEL according to available_commands.
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

