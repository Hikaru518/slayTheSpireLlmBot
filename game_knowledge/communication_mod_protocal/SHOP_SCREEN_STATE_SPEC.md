# Shop Screen State Specification (`screen_state` for `SHOP_SCREEN`)

This document specifies the shop-screen payload `game_state.screen_state` when `game_state.screen_type == "SHOP_SCREEN"`.

Authoritative source: `src/main/java/communicationmod/GameStateConverter.java` (`getShopScreenState()`).

Related schema: `docs/STATE_SCHEMA.json` (`definitions.ShopScreenState`, `ShopCard`, `ShopRelic`, `ShopPotion`).

Related command logic: `src/main/java/communicationmod/ChoiceScreenUtils.java` (`getShopScreenChoices()`, `makeShopScreenChoice()`).

---

## When SHOP_SCREEN state appears

`game_state.screen_state` follows the SHOP_SCREEN shape **only when**:

- `game_state.screen_type == "SHOP_SCREEN"`

This corresponds to the in-game `ShopScreen` UI being open.

---

## Model overview

SHOP_SCREEN state is a snapshot of:

- **Items for sale**: `cards`, `relics`, `potions` (each item includes `price`)
- **Card removal (purge)**: `purge_available`, `purge_cost`

---

## `screen_state` fields (SHOP_SCREEN)

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `cards` | object[] | yes | Cards for sale. Each entry is a Card plus `price` (int). |
| `relics` | object[] | yes | Relics for sale. Each entry is a Relic plus `price` (int). |
| `potions` | object[] | yes | Potions for sale. Each entry is a Potion plus `price` (int). |
| `purge_available` | boolean | yes | Whether card removal is currently available (`ShopScreen.purgeAvailable`). |
| `purge_cost` | int | yes | Current removal cost (`ShopScreen.actualPurgeCost`). |

Notes:

- The `cards` list is the concatenation of the shop’s colored and colorless cards (in that order).
- `price` values come from the shop’s internal pricing fields.

---

## How `choice_list` relates to SHOP_SCREEN

If `choose` is available, `game_state.choice_list` for SHOP_SCREEN is produced by `ChoiceScreenUtils.getShopScreenChoices()`.

Important behavior:

- `choice_list` contains only **affordable** actions/items:
  - includes `"purge"` only if `purge_available == true` **and** the player has enough gold for `purge_cost`
  - includes a card/relic/potion only if the player has enough gold for its `price`
- `screen_state.cards/relics/potions` can include items you **cannot** afford yet (those simply won’t appear in `choice_list`).

Selection behavior:

- `choose <index>` selects the 0-based index into the internal “available shop items” list:
  - `"purge"` (if available+affordable) is first, then affordable cards, relics, potions
- `choose <name>` can also work if it exactly matches an entry in `choice_list`, but duplicates are possible (prefer index).

---

## Invariants and edge cases

- **Arrays are always present**: `cards`, `relics`, `potions` are always included (possibly empty).
- **Affordability vs visibility**: `screen_state` represents what the shop is selling; `choice_list` represents what the bot can buy **right now** with current gold.
- **Purge opens GRID**: choosing `"purge"` opens a GRID selection screen (the next state will typically be `screen_type == "GRID"`).

