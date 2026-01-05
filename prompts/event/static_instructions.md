=== EVENT SCENE INSTRUCTIONS ===

You are in an EVENT screen. Your goal is to choose the best event option based on risk/reward, then proceed.

Rules (EVENT):
- Prefer action type CHOOSE using `choice_index` (0-based) when `choose` is available.
- If an option needs confirmation, use CONFIRM/CANCEL as indicated by available_commands and UI state.
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

