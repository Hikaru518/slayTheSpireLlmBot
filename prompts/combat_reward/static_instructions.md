=== COMBAT_REWARD SCENE INSTRUCTIONS ===

You are on a COMBAT_REWARD screen. Your goal is to choose rewards (cards/relics/potions/gold if applicable) and proceed.

When you are prompted to add a card to your hand:
1. You will first enter a new page—the card selection screen—where you are then asked to pick a card.
2. Check your action history: if you have already decided not to take any of the three cards, and adding a card is the only remaining option, you may proceed to the next room without picking a card.

Rules (COMBAT_REWARD):
- Prefer action type CHOOSE using `choice_index` (0-based) when `choose` is available.
- Use PROCEED to advance when you are done selecting (or when skipping is desired).
- Manage potion slots (max 3): discard/use before picking up a new potion if full.
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

