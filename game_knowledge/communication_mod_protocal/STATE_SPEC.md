# State Specification (Narrative)

This document specifies the JSON messages produced by CommunicationMod for external clients (bots/tools). It focuses on the **data structure** and **field semantics**, and is intended for humans to read.

Authoritative source: `src/main/java/communicationmod/GameStateConverter.java` and `src/main/java/communicationmod/CommunicationMod.java`.

## Message framing

- CommunicationMod writes **one JSON object per line** to the external process’ stdin.
- Messages are newline-delimited; clients should read line-by-line and parse each line as a standalone JSON document.

## Top-level message variants

CommunicationMod can emit two top-level shapes:

1) **SuccessResponse**: the normal state update (includes command availability and, when in a run, the full `game_state` payload).

2) **ErrorResponse**: emitted when the client submits an invalid command. This is **not** the same shape as SuccessResponse.

### 1) SuccessResponse (`CommunicationState`)

**Type:** object

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `available_commands` | string[] | yes | Commands currently accepted by the mod. Values are lowercase (e.g. `play`, `end`, `choose`, `state`) and may include dynamic “button text” commands like `proceed`, `skip`, `leave`, `return`, etc. |
| `ready_for_command` | boolean | yes | Whether the mod considers the game state “stable” and ready to accept a new command. This is derived from `GameStateListener.isWaitingForCommand()`. |
| `in_game` | boolean | yes | Whether the player is currently in a dungeon run (`CommandExecutor.isInDungeon()`). |
| `game_state` | object | conditional | Present **only when** `in_game == true`. Omitted entirely otherwise. |

**Important notes**

- `available_commands` is not a mere capability list; it is context-sensitive. For example, the mod may expose `proceed` instead of `confirm`, or `leave` instead of `cancel`, depending on the current screen and UI buttons.
- `ready_for_command` is the gating signal you typically want to wait on before sending commands (except `state`, which is always available and triggers an immediate send on the next update).

### 2) ErrorResponse

**Type:** object

Emitted when the mod catches `InvalidCommandException` while executing a client command (see `CommunicationMod.receivePreUpdate()`).

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `error` | string | yes | Human-readable error message (e.g., invalid command, missing argument, out-of-bounds index). |
| `ready_for_command` | boolean | yes | The mod’s current readiness at the time of the error. |

**Important notes**

- ErrorResponse does **not** include `available_commands`, `in_game`, or `game_state`.
- Clients should handle ErrorResponse as a separate top-level variant (do not assume `available_commands` exists).

## In-run payload: `game_state` object (`GameState`)

When `in_game == true`, `game_state` is present and contains the current snapshot of the run.

### Fields (always present)

| Field | Type | Meaning |
|------|------|---------|
| `screen_name` | string | Name of the game’s current screen enum (`AbstractDungeon.screen.name()`). |
| `is_screen_up` | boolean | Raw `AbstractDungeon.isScreenUp`. |
| `screen_type` | string | CommunicationMod’s current decision-context classification. Values are listed below. |
| `screen_state` | object | Variant object whose fields depend on `screen_type` (see “screen_state variants”). |
| `room_phase` | string | Current room phase (`AbstractDungeon.getCurrRoom().phase.toString()`), e.g. `COMBAT`, `EVENT`, `COMPLETE`. |
| `action_phase` | string | Current action manager phase (`AbstractDungeon.actionManager.phase.toString()`), commonly `WAITING_ON_USER` or `EXECUTING_ACTIONS`. |
| `room_type` | string | Simple class name of the current room (e.g. `MonsterRoom`, `EventRoom`, `ShopRoom`, `RestRoom`, `TreasureRoom`, etc.). |
| `current_hp` | int | Player current HP. |
| `max_hp` | int | Player max HP. |
| `floor` | int | Current floor number (`AbstractDungeon.floorNum`). |
| `act` | int | Current act number (`AbstractDungeon.actNum`). |
| `act_boss` | string | Current act’s visible boss key (`AbstractDungeon.bossKey`). |
| `gold` | int | Player gold. |
| `seed` | long | Run seed (`Settings.seed`). |
| `class` | string | Player class enum name (`chosenClass.name()`), e.g. `IRONCLAD`, `THE_SILENT`, `DEFECT`, `WATCHER`. |
| `ascension_level` | int | Current ascension level. |
| `relics` | Relic[] | Player relic list. |
| `deck` | Card[] | Master deck cards (`player.masterDeck.group`). |
| `potions` | Potion[] | Potion slots; empty slots are represented as a “Potion Slot” object (see Potion). |
| `map` | MapNode[] | Dungeon map nodes (flattened). Only nodes that have edges are included. |
| `keys` | Keys | `{ ruby, emerald, sapphire }` booleans indicating key ownership. |

### Fields (conditionally present)

| Field | Type | When present | Meaning |
|------|------|--------------|---------|
| `current_action` | string | When `AbstractDungeon.actionManager.currentAction != null` | Simple class name of the currently executing action. |
| `choice_list` | string[] | When `CommandExecutor.isChooseCommandAvailable()` is true | Choices that can be selected via the `choose` command. Values are lowercase strings produced by `ChoiceScreenUtils.getCurrentChoiceList()`. |
| `combat_state` | CombatState | When `room_phase == COMBAT` | Combat-only snapshot (hand/piles/monsters/etc.). |

## `screen_type` values

`screen_type` is derived from `ChoiceScreenUtils.getCurrentChoiceType()` and uses the following values:

- `EVENT`
- `CHEST`
- `SHOP_ROOM`
- `REST`
- `CARD_REWARD`
- `COMBAT_REWARD`
- `MAP`
- `BOSS_REWARD`
- `SHOP_SCREEN`
- `GRID`
- `HAND_SELECT`
- `GAME_OVER`
- `COMPLETE`
- `NONE`

**Important notes**

- `SHOP_ROOM` is a “room context” (standing in a shop room before opening the shop UI). In this state, `screen_state` is an empty object `{}`.
- `COMPLETE` and `NONE` typically have `screen_state` as `{}`.

## Shared sub-objects

### `Card`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `id` | string | yes | Card ID (`card.cardID`). |
| `name` | string | yes | Localized card name. |
| `uuid` | string | yes | UUID string (`card.uuid`). |
| `type` | string | yes | Card type enum name. |
| `rarity` | string | yes | Card rarity enum name. |
| `cost` | int | yes | Cost for turn (`card.costForTurn`). `-1` means X-cost; `-2` means unplayable. |
| `upgrades` | int | yes | Times upgraded (`card.timesUpgraded`). |
| `has_target` | boolean | yes | Whether the card targets an enemy (or self+enemy). |
| `exhausts` | boolean | yes | Whether the card exhausts on use. |
| `ethereal` | boolean | yes | Whether the card is ethereal. |
| `misc` | int | no | Present only when `card.misc != 0`. |
| `is_playable` | boolean | no | Present only when monsters are available (`AbstractDungeon.getMonsters() != null`). Uses `card.canUse(player, null)`; may be true even if a legal target is required and none is provided here. |

### `Relic`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `id` | string | yes | Relic ID (`relic.relicId`). |
| `name` | string | yes | Localized relic name. |
| `counter` | int | yes | Relic counter (often `-1` when unused). |

### `Potion`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `id` | string | yes | Potion ID (`potion.ID`). Empty slot uses `Potion Slot`. |
| `name` | string | yes | Localized potion name. |
| `can_use` | boolean | yes | Whether the potion can currently be used. |
| `can_discard` | boolean | yes | Whether the potion can currently be discarded. |
| `requires_target` | boolean | yes | Whether the potion is thrown (`potion.isThrown`). |

**Potion Slot representation**

If the potion is a `PotionSlot`, then:

- `id == "Potion Slot"`
- `can_use == false`
- `can_discard == false`

### `Orb`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `id` | string | yes | Orb ID. |
| `name` | string | yes | Localized orb name. |
| `evoke_amount` | int | yes | Evoke amount. |
| `passive_amount` | int | yes | Passive amount. |

### `Power`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `id` | string | yes | Power ID (`power.ID`). |
| `name` | string | yes | Localized power name. |
| `amount` | int | yes | Stack count. |
| `damage` | int | no | Present only when the power has a `damage` field. |
| `card` | Card | no | Present only when the power has a `card` field (e.g. Nightmare-like effects). |
| `misc` | int | no | Best-effort extra numeric derived from one of: `basePower`, `maxAmt`, `storedAmount`, `hpLoss`, `cardsDoubledThisTurn` (first match wins). |
| `just_applied` | boolean | no | Present only when the power has `justApplied` or `skipFirst` (e.g. Ritual). |

### `MapNode` (two shapes)

CommunicationMod uses **two related map node shapes**:

- **MapNodeLite**: `{ x, y, symbol }` (used for “current/next node” choices on the MAP screen).
- **MapNodeWithEdges**: `{ x, y, symbol, parents, children }` (used for the full `game_state.map` graph).

#### MapNodeLite

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `x` | int | yes | X coordinate. |
| `y` | int | yes | Y coordinate (depth/floor within act). |
| `symbol` | string | yes | Map symbol (e.g. `M`, `?`, `$`, `T`, `R`, `E`). |

#### MapNodeWithEdges

The full map (`game_state.map`) is emitted as a **flattened list** of nodes that have edges. Each emitted node includes its edge endpoints encoded as coordinate objects.

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `x` | int | yes | X coordinate. |
| `y` | int | yes | Y coordinate (depth/floor within act). |
| `symbol` | string | yes | Map symbol (e.g. `M`, `?`, `$`, `T`, `R`, `E`). |
| `children` | {x:int,y:int}[] | yes | Outgoing edge destinations from this node (may be empty). |
| `parents` | {x:int,y:int}[] | yes | Incoming edge sources into this node (may be empty). |

### `Keys`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `ruby` | boolean | yes | Ruby key acquired. |
| `emerald` | boolean | yes | Emerald key acquired. |
| `sapphire` | boolean | yes | Sapphire key acquired. |

## Combat payload: `combat_state` (`CombatState`)

Present only when `room_phase == COMBAT`.

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `hand` | Card[] | yes | Cards in hand. |
| `draw_pile` | Card[] | yes | Draw pile. |
| `discard_pile` | Card[] | yes | Discard pile. |
| `exhaust_pile` | Card[] | yes | Exhaust pile. |
| `limbo` | Card[] | yes | Limbo zone cards. |
| `card_in_play` | Card | no | Present only if `player.cardInUse != null`. |
| `player` | CombatPlayer | yes | Player combat snapshot. |
| `monsters` | Monster[] | yes | Monster list (includes dead/escaped). |
| `turn` | int | yes | Current combat turn (`GameActionManager.turn`). |
| `cards_discarded_this_turn` | int | yes | Discards this turn (`GameActionManager.totalDiscardedThisTurn`). |
| `times_damaged` | int | yes | Times damaged this combat (`player.damagedThisCombat`). |

**Note:** the draw pile order is reported as-is; it is not shuffled for the client.

### `CombatPlayer`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `current_hp` | int | yes | Player current HP. |
| `max_hp` | int | yes | Player max HP. |
| `block` | int | yes | Current block. |
| `energy` | int | yes | Current energy (`EnergyPanel.totalCount`). |
| `powers` | Power[] | yes | Player powers. |
| `orbs` | Orb[] | yes | Player orbs (Defect), may be empty for other classes. |

### `Monster`

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `id` | string | yes | Monster ID. |
| `name` | string | yes | Localized monster name. |
| `current_hp` | int | yes | Current HP. |
| `max_hp` | int | yes | Max HP. |
| `block` | int | yes | Current block. |
| `intent` | string | yes | Monster intent name. If player has Runic Dome, this is forced to `NONE`. |
| `half_dead` | boolean | yes | Half-dead status (reviving monsters). |
| `is_gone` | boolean | yes | Dead or escaped. |
| `powers` | Power[] | yes | Monster powers. |
| `move_id` | int | no | Next move ID when move info is available. |
| `move_base_damage` | int | no | Base damage for next move when available. |
| `move_adjusted_damage` | int | no | Damage shown on intent (after buffs) when available. |
| `move_hits` | int | no | Hit count when available (defaults to 1 for non-multi). |
| `last_move_id` | int | no | Previous move ID if available. |
| `second_last_move_id` | int | no | Move ID from two moves ago if available. |

## `screen_state` variants (by `screen_type`)

`screen_state` is always an object. Its fields depend on `screen_type`.

### EVENT

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `event_id` | string | yes | Best-effort event ID. May be empty for some modded events. |
| `event_name` | string | yes | Localized event name. |
| `body_text` | string | yes | Current body text with formatting removed. |
| `options` | object[] | yes | Option list in on-screen order. |

Each option object contains:

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `text` | string | yes | Full option text. |
| `disabled` | boolean | yes | Whether the option is disabled. |
| `label` | string | yes | Short label extracted from the option text. |
| `choice_index` | int | no | Present only for enabled options; indices are densely assigned (0..N-1) over enabled options. |

### CHEST

| Field | Type | Required |
|------|------|----------|
| `chest_type` | string | yes |
| `chest_open` | boolean | yes |

### REST

| Field | Type | Required |
|------|------|----------|
| `has_rested` | boolean | yes |
| `rest_options` | string[] | yes |

### SHOP_ROOM

`screen_state` is an empty object `{}`.

### CARD_REWARD

| Field | Type | Required |
|------|------|----------|
| `bowl_available` | boolean | yes |
| `skip_available` | boolean | yes |
| `cards` | Card[] | yes |

### COMBAT_REWARD

| Field | Type | Required |
|------|------|----------|
| `rewards` | object[] | yes |

Each reward object always contains:

| Field | Type | Required |
|------|------|----------|
| `reward_type` | string | yes |

And conditionally contains one of:

- `gold` (int)
- `relic` (Relic)
- `potion` (Potion)
- `link` (Relic) — for sapphire key link

### MAP

| Field | Type | Required |
|------|------|----------|
| `current_node` | MapNodeLite | no |
| `next_nodes` | MapNodeLite[] | yes |
| `first_node_chosen` | boolean | yes |
| `boss_available` | boolean | yes |

### BOSS_REWARD

| Field | Type | Required |
|------|------|----------|
| `relics` | Relic[] | yes |

### SHOP_SCREEN

| Field | Type | Required | Notes |
|------|------|----------|------|
| `cards` | object[] | yes | Each item is a Card plus `price` (int). |
| `relics` | object[] | yes | Each item is a Relic plus `price` (int). |
| `potions` | object[] | yes | Each item is a Potion plus `price` (int). |
| `purge_available` | boolean | yes | Whether purge is available. |
| `purge_cost` | int | yes | Purge cost. |

### GRID

| Field | Type | Required |
|------|------|----------|
| `cards` | Card[] | yes |
| `selected_cards` | Card[] | yes |
| `num_cards` | int | yes |
| `any_number` | boolean | yes |
| `for_upgrade` | boolean | yes |
| `for_transform` | boolean | yes |
| `for_purge` | boolean | yes |
| `confirm_up` | boolean | yes |

### HAND_SELECT

| Field | Type | Required |
|------|------|----------|
| `hand` | Card[] | yes |
| `selected` | Card[] | yes |
| `max_cards` | int | yes |
| `can_pick_zero` | boolean | yes |

### GAME_OVER

| Field | Type | Required |
|------|------|----------|
| `score` | int | yes |
| `victory` | boolean | yes |

### COMPLETE / NONE

`screen_state` is typically an empty object `{}`.

