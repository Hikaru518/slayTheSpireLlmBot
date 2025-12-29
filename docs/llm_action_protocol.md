### LLM Action Protocol (v0.3) — JSON Actions -> CommunicationMod Commands

This document defines the **LLM-output protocol** used by this bot, which is **NOT the same** as the CommunicationMod stdout command protocol.

- **LLM output**: a strict JSON object with structured actions (`action_list`).
- **Bot execution**: converts each action object into an **actual CommunicationMod command line** and writes it to stdout.

#### Top-level JSON shape (strict)

The model MUST output **ONLY** one JSON object with exactly these keys:

```json
{
  "action_list": [ { "type": "..." }, { "type": "..." } ],
  "reason": "..."
}
```

Rules:
- **No extra keys** at the top level.
- **No markdown fences**.
- **No text before/after** the JSON.
- `action_list` must be a **non-empty** list of objects (use `{"type":"WAIT"}` if unsure).
- `reason` must be a string (can be empty).

#### Action object rules (strict)

Every action object MUST:
- have a required string field: `type`
- have **only** the keys defined for that `type` (no extras)

All `type` values are case-insensitive, but this spec uses UPPERCASE.

---

### Action Types and Mapping

#### 1) PLAY (COMBAT only)

**Why**: `PLAY <CardIndex>` is unstable across multi-step execution (hand indices shift after playing a card).  
So the model must reference cards by **uuid**, and the bot resolves `uuid -> current hand index` right before sending.

**LLM JSON**

```json
{ "type": "PLAY", "card_uuid": "53b59493-9f17-49e6-ab96-c39148e10480" }
```

Optional target:

```json
{ "type": "PLAY", "card_uuid": "53b59493-9f17-49e6-ab96-c39148e10480", "target_index": 0 }
```

Fields:
- `card_uuid` (required, string): must match one entry in `game_state.combat_state.hand[].uuid` at execution time.
- `target_index` (optional, int): the CommunicationMod target index (0-based) for targeted cards.

**Execution mapping (bot -> CommunicationMod)**
- Resolve current hand index (1-based; special-case 10th card uses index 0) from the latest state.
- Send:
  - `PLAY <CardIndex>` if `target_index` is absent
  - `PLAY <CardIndex> <TargetIndex>` if `target_index` is present

Failure behavior:
- If `card_uuid` is not found in the current hand, the bot **stops the remaining queued actions** and triggers a **fresh suggestion** (no blind execution).

---

#### 2) END

**LLM JSON**

```json
{ "type": "END" }
```

**Execution mapping**
- Send `END`

---

#### 3) WAIT

**LLM JSON**

```json
{ "type": "WAIT" }
```

Optional frames:

```json
{ "type": "WAIT", "frames": 60 }
```

Fields:
- `frames` (optional, int): CommunicationMod WAIT frames.

**Execution mapping**
- Send `WAIT` or `WAIT <frames>`

---

#### 4) CHOOSE

**LLM JSON**

By index:

```json
{ "type": "CHOOSE", "choice_index": 0 }
```

Or by name (mutually exclusive with `choice_index`):

```json
{ "type": "CHOOSE", "choice_name": "SKIP" }
```

Fields:
- `choice_index` (optional, int)
- `choice_name` (optional, string)
- Exactly one of them must be provided.

**Execution mapping**
- Send `CHOOSE <ChoiceIndex>` OR `CHOOSE <ChoiceName>`

---

#### 5) POTION

**LLM JSON**

```json
{ "type": "POTION", "mode": "use", "slot": 0 }
```

Optional target:

```json
{ "type": "POTION", "mode": "use", "slot": 0, "target_index": 1 }
```

Fields:
- `mode` (required, string): `"use"` or `"discard"`
- `slot` (required, int): potion slot (0-based)
- `target_index` (optional, int): target index (0-based) if needed

**Execution mapping**
- Send `POTION <use|discard> <slot>` or `POTION <use|discard> <slot> <target_index>`

---

#### 6) Simple one-word commands (no args)

Each of the following has no extra fields and maps 1:1 to CommunicationMod:

- `{ "type": "SKIP" }` -> `SKIP`
- `{ "type": "PROCEED" }` -> `PROCEED`
- `{ "type": "CONFIRM" }` -> `CONFIRM`
- `{ "type": "RETURN" }` -> `RETURN`
- `{ "type": "CANCEL" }` -> `CANCEL`
- `{ "type": "LEAVE" }` -> `LEAVE`
- `{ "type": "STATE" }` -> `STATE`

---

### Execution semantics (auto-run)

- The bot executes `action_list` **one action per state**:
  - send one command
  - wait for the next state (and `ready_for_command == true`)
  - then send the next action
- The **LLM decides** how many actions to output in `action_list`.
- The bot enforces safety guards (`in_game`, `ready_for_command`, scene gating, and resolvability).

