## `game_state.map` (full map graph)

### Type

`game_state.map` is an array of **MapNodeWithEdges** objects:

- **`x`**: int
- **`y`**: int
- **`symbol`**: string
- **`children`**: `[{x:int,y:int}, ...]`
- **`parents`**: `[{x:int,y:int}, ...]`

### Semantics

- **Coordinates**:
  - **`x`** is the horizontal column.
  - **`y`** is the depth within the act (increases as you go upward on the map).
- **Edges**:
  - `children` are outgoing edges from `(x,y)` to the next map nodes.
  - `parents` are incoming edges into `(x,y)`.
- **Flattening rule**:
  - Only nodes with edges are emitted (`node.hasEdges() == true`). Nodes without edges may be missing from this list.

### Symbols

`symbol` comes from `MapRoomNode.getRoomSymbol(true)` and matches the game’s map icons.

Common values:
- **`M`**: Monster
- **`?`**: Event
- **`$`**: Shop
- **`R`**: Rest site
- **`T`**: Treasure
- **`E`**: Elite

Mods may introduce additional symbols.

---

## `screen_state` when `screen_type == "MAP"` (map decision state)

### Type

When `game_state.screen_type == "MAP"`, `game_state.screen_state` contains:

- **`current_node`** *(optional)*: MapNodeLite (`{x,y,symbol}`), present when `AbstractDungeon.getCurrMapNode() != null`
- **`next_nodes`**: MapNodeLite[]
- **`first_node_chosen`**: boolean
- **`boss_available`**: boolean

### Semantics

- **Before first node is chosen** (`first_node_chosen == false`):
  - `next_nodes` contains the act’s starting row nodes that have edges.
- **After first node is chosen**:
  - `next_nodes` contains all nodes that are connected from `current_node` by either:
    - normal connections, or
    - Winged Boots style connections.

### Boss special-case

The boss is not selected by clicking a normal `MapRoomNode`. CommunicationMod indicates boss selection via:

- **`boss_available == true`**, and
- `choice_list` typically contains **`"boss"`** as a legal choice.

---

## `choice_list` and choosing a node

When `choose` is available, `game_state.choice_list` is present.

For the map screen:

- Entries are usually **`"x=<n>"`** (and sometimes `"boss"`).
- The `"x=<n>"` string encodes **only `x`**, not `(x,y)`.

Therefore:

- To interpret which map node `"x=<n>"` refers to, use **`screen_state.next_nodes`** (it contains the full `(x,y,symbol)` for each currently legal node).
- The `choose` command supports either:
  - **index-based** selection: `choose <index>` where `<index>` is the 0-based index into `choice_list`, or
  - **string-based** selection: `choose x=<n>` or `choose boss` if present in `choice_list`.


