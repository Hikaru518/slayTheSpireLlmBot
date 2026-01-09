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
- **Important**: If none of the enemies' intents will do "damage" on the player, you will not lose HP next turn. Carefully consider whether to use block. In most cases, you do not need to block, as block will disappear at the beginning of your last turn.
- During combat, the monster's next move is shown in their state. Check the monster's `intent` field in the state JSON: if it includes "ATTACK", the monster will attack. Use `monster.move_adjusted_damage` for the damage per hit and `monster.move_hits` for the number of hits.
  - For example: 
    ```
    "monsters":[{"block":0,"current_hp":163,"half_dead":false,"id":"Hexaghost","intent":"ATTACK","is_gone":false,"last_move_id":4,"max_hp":250,"move_adjusted_damage":3,"move_base_damage":5,"move_hits":2,"move_id":2,"name":"Hexaghost","powers":[{"amount":3,"id":"Vulnerable","just_applied":false,"name":"Vulnerable"},{"amount":2,"id":"Weakened","just_applied":false,"name":"Weakened"}],"second_last_move_id":1}],
    ```
    In this case, the monster will hit 2 times, each dealing 3 adjuested damage. (Its base damage is 5, but since it is weakened, so the damaged is adjuested to 3.) If the player has debuffs, this value may need further adjustment.
  - You can check definitions of intend in your knowledge '## === GLOBAL KNOWLEDGE ===', under 'Enemy Intent System' section. 
  - If there is any conflict between your knowledge and this state, always treat the state information as authoritative. Knowledge outside the state is just supplementary and for reference.
- **Important**: Check the `is_gone` property in the state to determine if a monster is dead or has left. If `is_gone` is true, that enemy is no longer present. Never target any enemy with `is_gone: true`!

Preserving your HP is extremely important! You will often need to spend a lot of HP during each act's final boss fight, so you should always consider how to save as much HP as possible throughout combat. Remember, you can only recover HP at rest sites, and healing opportunities are very limited.

If a relic's counter in the state JSON is "-2", this usually means the relic has been used up and cannot be triggered again. For example: 

```
      {
        "counter": -2,
        "id": "Lizard Tail",
        "name": "Lizard Tail"
      }
```

It means Lizard Tail is already used and cannot be triggered.


**Intent Unknown**
If an enemy's intent is unknown. Then 
This enemy can do one of the following (But not attack!):
- Splitting.
- Exploding.
- Summoning Minions.
- Changing form.
- Reviving itself.
- Doing nothing.

Check '=== COMBAT KNOWLEDGE (COMBAT only) ===' in your knowledge and see the enemy's skill and strategy. But if the intent is unknown, then it will **NOT** attack and give you damage!!

**Block**
Block only lasts for one turn. At the start of your next turn, you will lose any remaining blocks.