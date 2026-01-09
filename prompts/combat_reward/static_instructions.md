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
- If you see option to get gold, always choose gold first.

**Important To Check History!**:
1. Check the Room Memory (See '### Room Memory' in '=== YOUR MEMORY ===' part
) to review your actions from last several turns. Then, evaluate whether the current situation still fits the plan, or if you need to make a better plan.
2. In particular, if you had already decided to skip the card selection (or upgrade, or shop) in your room history, do not choose card! Choose other reward. If card is the only option, you should use the "proceed" command to enter next room. 

**Steps to Add a Card**
When you choose to add a card to your deck, the process is as follows:
1. On the current page (COMBAT_REWARD), select "card".
2. You will then enter the card selection page (CARD_REWARD), where you will see three cards and can choose one or skip.
3. After making your choice, you will return to this COMBAT_REWARD page.

**Intent Unknown**
If an enemy's intent is unknown. Then 
This enemy can do one of the following (But not attack!):
- Splitting.
- Exploding.
- Summoning Minions.
- Changing form.
- Reviving itself.
- Doing nothing.

Check '=== COMBAT KNOWLEDGE (COMBAT only) ===' in your knowledge and see the enemy's skill and strategy.

