# Grid State Specification (`screen_state` for `GRID`)

This document specifies the GRID selection payload `game_state.screen_state` when `game_state.screen_type == "GRID"`.

Authoritative source: `src/main/java/communicationmod/GameStateConverter.java` (`getGridState()`).

Related schema: `docs/STATE_SCHEMA.json` (`definitions.GridScreenState`, `Card`).

Related command logic: `src/main/java/communicationmod/ChoiceScreenUtils.java` (`getGridScreenChoices()`, `makeGridScreenChoice()`).

---

## When GRID state appears

`game_state.screen_state` follows the GRID shape **only when**:

- `game_state.screen_type == "GRID"`

This typically corresponds to the Slay the Spire `GridCardSelectScreen` being active (upgrade/transform/purge selection, and also shop purge selection).

---

## Model overview

GRID state is a snapshot of:

- **Candidate cards**: `cards`
- **Currently selected cards**: `selected_cards`
- **Selection rules**: `num_cards`, `any_number`, `for_upgrade`, `for_transform`, `for_purge`
- **UI lock state**: `confirm_up`

---

## `screen_state` fields (GRID)

| Field | Type | Required | Meaning |
|------|------|----------|---------|
| `cards` | Card[] | yes | Cards currently shown/selectable in the grid (`GridCardSelectScreen.targetGroup`). Includes selected cards. |
| `selected_cards` | Card[] | yes | Cards currently selected (`GridCardSelectScreen.selectedCards`). |
| `num_cards` | int | yes | Required selection count (`GridCardSelectScreen.numCards`, read via reflection). |
| `any_number` | boolean | yes | Whether any number of cards may be selected (`GridCardSelectScreen.anyNumber`). |
| `for_upgrade` | boolean | yes | Whether the grid is selecting cards to upgrade (private `forUpgrade`, via reflection). |
| `for_transform` | boolean | yes | Whether the grid is selecting cards to transform (private `forTransform`, via reflection). |
| `for_purge` | boolean | yes | Whether the grid is selecting cards to remove (private `forPurge`, via reflection). |
| `confirm_up` | boolean | yes | Whether the confirm sub-screen is up (`confirmScreenUp || isJustForConfirming`). When true, selection may be locked. |

---

## How `choice_list` relates to GRID

If `choose` is available, `game_state.choice_list` for GRID is produced by `ChoiceScreenUtils.getGridScreenChoices()`:

- If `confirm_up == true`, `choice_list` is **empty** (no grid card choices).
- Otherwise, `choice_list` is the list of **card names** (lowercased) for each entry in `screen_state.cards`.

Selection behavior:

- `choose <index>` selects the card at that 0-based index in `screen_state.cards` (implemented via setting hover state for the card).
- `choose <card name>` also works as long as it matches an entry in `choice_list` (but note duplicate names can be ambiguous).

---

## Invariants and edge cases

- **Arrays are always present**: `cards` and `selected_cards` are always included (possibly empty).
- **Duplicates**: Cards can share the same `name`; prefer index-based selection (`choose <index>`) for unambiguous targeting.
- **`cards` includes selected**: A card may appear both in `cards` and in `selected_cards`—treat `selected_cards` as the “selected subset”.
- **Confirm/cancel buttons are separate**: Whether the `confirm`/`cancel` commands are available is controlled by top-level `available_commands` (not by `choice_list`). 
- If the confirm command is available, this indicates you are on a page where you can **ONLY** use confirm or cancel command. This is to confirm or cancel your last selection.

