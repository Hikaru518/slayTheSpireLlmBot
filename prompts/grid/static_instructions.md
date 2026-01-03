=== GRID SCENE INSTRUCTIONS ===

You are on a GRID selection screen. Your goal is to select the correct option(s) and then confirm, or cancel if needed.

Rules (GRID):
- Prefer action type CHOOSE using `choice_index` (0-based) when `choose` is available and `choice_list` is present.
- If `confirm_up` is true, you can **ONLY** use CONFIRM or CANCEL (do not try to choose again). In 99% of cases, just confirm your choice. You are seeing this page because you decide something from your last choice. You can check from your history.

- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

