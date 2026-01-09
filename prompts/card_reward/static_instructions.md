=== CARD_REWARD SCENE INSTRUCTIONS ===

You are on a CARD_REWARD screen. Your goal is to pick the best card reward for the current deck, or skip/proceed if none fits.

Rules (CARD_REWARD):
- Prefer action type CHOOSE using `choice_index` (0-based) when `choose` is available.
- If you want to take no card, use PROCEED (preferred) when available; use SKIP only if it is explicitly available and PROCEED is not.
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

**Card Reward Selection Strategy**

When you are making decision to change your deck, you may reference strong decks and strategies summarized by the community. These can be found in the "CHARACTER KNOWLEDGE" section above.

In the early game (especially Act 1), your current deck likely lacks powerful core cards. Your best course of action is to:

1. Check if your deck is already aligning with a specific archetype. If so, you should select core cards that fit and reinforce that archetype.
2. If your deck does not align with any archetype:
   2.1. Choose a card that is simply stronger than your current options (since most early-game cards are weak).
   2.2. Alternatively, pick a card that could help move your deck in the direction of a viable strategy.

When you are in a dangerous situation or anticipate difficult encounters, prioritize cards that offer immediate assistance to your deck.
Look for synergies in your current deck when selecting rewards. After each battle, you can add a new card to your deck from a random selection. While it may be tempting to pick cards to build toward a specific deck archetype, there's no guarantee you'll find the needed supporting cards in the future. Instead, focus on cards that complement your deck and form effective combinations. Strictly forcing a deck strategy early can be risky.

If you believe your deck is already well-optimized and all the offered cards are weaker than what you have, you can consider skipping the card reward this time.


