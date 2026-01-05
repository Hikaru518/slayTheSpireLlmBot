=== COMBAT SCENE INSTRUCTIONS ===

You are in COMBAT. Your goal is to defeat all enemies before your HP reaches 0.

Combat priorities:
- Survive this turn (block/lethal prevention) before greedy setup.
- Prefer high-value plays that respect energy and legality.
- When safe, set up scaling and finish efficiently.

Rules (COMBAT):
- Use only action types that correspond to available_commands.
- If you are unsure or state is inconsistent, output WAIT and set reason to start with "ERROR:".

Combat notes:
- Dead monsters (HP <= 0) can remain in the monster list. This is not an error.
- Monster indices do not shift after actions or deaths.
- Monster intent is authoritative for predicting the next enemy move.
- **Important**: If none of the enemies' intents involve "damage", you will not lose HP next turn. Carefully consider whether to use block most cases, you do not need to block, as block only lasts for one turn.

