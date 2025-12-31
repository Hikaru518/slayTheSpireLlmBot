# Combat State Specification (`combat_state`)

This document specifies the combat-scene payload `game_state.combat_state` emitted by CommunicationMod.

Authoritative source: `src/main/java/communicationmod/GameStateConverter.java` (`getCombatState()`, `convertMonsterToJson()`, `convertPlayerToJson()`).

Related schema: `docs/STATE_SCHEMA.json` (`definitions.CombatState`, `Monster`, `CombatPlayer`, `Card`, `Power`, `Orb`).

## When `combat_state` appears

- `combat_state` is present **only when** `game_state.room_phase == "COMBAT"` (i.e., `AbstractRoom.RoomPhase.COMBAT`).
- It may still be emitted when it is not currently the player’s input window; clients should use top-level `ready_for_command` and `available_commands` to decide whether commands will be accepted.

## Model overview

`combat_state` is a snapshot of:

- **Zones**: `hand`, `draw_pile`, `discard_pile`, `exhaust_pile`, `limbo`, and optional `card_in_play`
- **Actors**: `player`, `monsters`
- **Counters**: `turn`, `cards_discarded_this_turn`, `times_damaged`

## `combat_state` fields

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `hand` | Card[] | yes | Cards currently in the player hand (`AbstractDungeon.player.hand.group`). |
| `draw_pile` | Card[] | yes | Current draw pile (`AbstractDungeon.player.drawPile.group`). |
| `discard_pile` | Card[] | yes | Current discard pile (`AbstractDungeon.player.discardPile.group`). |
| `exhaust_pile` | Card[] | yes | Current exhaust pile (`AbstractDungeon.player.exhaustPile.group`). |
| `limbo` | Card[] | yes | Cards in limbo (`AbstractDungeon.player.limbo.group`). Limbo is used for many in-flight effects/animations. |
| `card_in_play` | Card | no | Present only if `AbstractDungeon.player.cardInUse != null`. This is the card currently being used/animated. |
| `player` | CombatPlayer | yes | Player combat snapshot (HP/block/energy/powers/orbs). |
| `monsters` | Monster[] | yes | Encounter monster list, including dead/escaped monsters. |
| `turn` | int | yes | Combat turn counter (`GameActionManager.turn`). |
| `cards_discarded_this_turn` | int | yes | Total discards this turn (`GameActionManager.totalDiscardedThisTurn`). |
| `times_damaged` | int | yes | Times the player has been damaged this combat (`AbstractDungeon.player.damagedThisCombat`). |

## Combat invariants and edge cases

- **Arrays are always present**: `hand`, `draw_pile`, `discard_pile`, `exhaust_pile`, and `limbo` are always included (possibly empty arrays).
- **Draw pile order**: `draw_pile` is emitted in the engine’s internal list order. It is **not randomized** for the client.
- **Transient duplication across zones**: during action resolution/animations, the same card may appear in `card_in_play` and also in `limbo` (or another pile). Treat this as a snapshot of engine state, not a strict accounting ledger.
- **Monsters include dead/escaped**: filter with `monster.is_gone == true` if you only want active targets.
- **Intent privacy (Runic Dome)**:
  - If the player has `Runic Dome`, each monster’s `intent` is forced to `NONE`.
  - In this case the mod also does not emit `move_*` fields (because it does not read move info when Runic Dome is active).
- **Optional move info**: `move_id`, `move_base_damage`, `move_adjusted_damage`, `move_hits` appear only when move info is available.
  - `move_hits` is normalized to `1` for non-multi attacks even if the underlying multiplier is `0`.

## `CombatPlayer`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `current_hp` | int | yes | Player current HP. |
| `max_hp` | int | yes | Player max HP. |
| `block` | int | yes | Player current block. |
| `energy` | int | yes | Player current energy (`EnergyPanel.totalCount`). |
| `powers` | Power[] | yes | Player powers (buffs/debuffs). |
| `orbs` | Orb[] | yes | Player orb slots (`player.orbs`). Usually `[]` for non-Defect characters. |

## `Monster`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `id` | string | yes | Monster ID. |
| `name` | string | yes | Localized monster name. |
| `current_hp` | int | yes | Current HP. |
| `max_hp` | int | yes | Max HP. |
| `block` | int | yes | Current block. |
| `intent` | string | yes | Monster intent enum name. If the player has Runic Dome, this is forced to `NONE`. |
| `half_dead` | boolean | yes | Half-dead status (reviving enemies). |
| `is_gone` | boolean | yes | Whether the monster is dead or escaped (`monster.isDeadOrEscaped()`). |
| `powers` | Power[] | yes | Monster powers. |
| `move_id` | int | no | Next move ID when move info is available. |
| `move_base_damage` | int | no | Base damage for the next move when available. |
| `move_adjusted_damage` | int | no | Damage number shown on intent (after buffs) when available. |
| `move_hits` | int | no | Hit count when available (defaults to 1 for non-multi). |
| `last_move_id` | int | no | Previous move ID when available (`monster.moveHistory`). |
| `second_last_move_id` | int | no | Move ID from two moves ago when available (`monster.moveHistory`). |

