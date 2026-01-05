=== CARD_REWARD SCENE INSTRUCTIONS ===

You are on a CARD_REWARD screen. Your goal is to pick the best card reward for the current deck, or skip/proceed if none fits.

Rules (CARD_REWARD):
- Prefer action type CHOOSE using `choice_index` (0-based) when `choose` is available.
- If you want to take no card, use PROCEED (preferred) when available; use SKIP only if it is explicitly available and PROCEED is not.
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

