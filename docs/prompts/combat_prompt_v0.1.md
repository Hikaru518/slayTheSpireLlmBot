> 注意：本文档 **已过时**，仅作历史参考（对应早期 Draft v0.1）。  
> 当前实现（v0.3，`action_list` 协议、`PLAY` 用 `card_uuid`、动态上下文使用 raw `state_json` 等）请阅读：`docs/prompts/combat_prompt_v0.3.md`。

---

## Combat Prompt (Draft v0)

> Status: **Draft v0**（部分内容已在代码中落地；其余仍包含 **Proposed/TBD** 项待进一步迭代）
>
> Scope: **COMBAT scene prompt design** + **与实现一致的落地说明**（便于后续维护与扩展）。

---

### 1. 背景与参考

- **当前战斗 prompt 获取方式（实现一致）**：
  - GUI：在界面中查看当前渲染的 prompt（`SuggestionGenerator.render_prompt()`）
  - 日志：`suggestion_generator.py` 会输出完整 prompt（`LLM prompt ...`）
- **运行时模板文件（实现一致）**：
  - COMBAT static：`prompts/combat/static_instructions.md`
  - COMBAT history：`prompts/combat/history_command.md`
  - shared static（非 COMBAT 场景）：`prompts/shared/static_instructions.md`
- **参考项目总结**：`slayTheSpireLlmBot/docs/reference_projects/SlayTheSpireSummary.md`（重点参考其 **3.4 提示词设计与场景分析**）
- **命令规范（权威）**：`CommunicationMod/docs/API_REFERENCE.md`

#### 1.1 参考项目（SlayTheSpireAI）提示词要点（摘取成可执行原则）

来自 `SlayTheSpireSummary.md` 3.4 的高层要点（本项目落地时做了适配）：

- **信息分层**：系统指令（规则）与动态状态（当前局面）分离，保持稳定前缀以利于缓存与一致性。
- **操作指导明确**：对可执行动作给出严格格式与索引约束，减少无效输出。
- **减少无关信息**：只提供决策所需上下文，避免把大块原始状态（raw json）直接塞进 prompt。
- **强约束输出**：用结构化格式输出，降低解析风险与多余文本。

#### 1.2 模板加载与拼装（实现说明）

当前实现使用文件化模板（位于项目根目录 `prompts/`），由 `prompt_engine.py` 负责加载/缓存，并支持：

- `{{include: relative/path/to/file.md}}`：包含其它模板片段（相对路径以“当前文件目录”为基准）
- `{{var:name}}`：运行时变量替换（例如 COMBAT 的 `{{var:gameplay_knowledge_block}}`、`{{var:history_commands_json}}`）

---

### 2. 目标与非目标

#### 2.1 目标（Goals）

- **战斗场景提示词更短、更稳**：减少 token、减少“读不完/读错重点”的风险。
- **只保留战斗必要信息**：避免传入整段 `combat_state` raw json。
- **移除战斗场景的构筑知识**：战斗回合决策不需要流派构建长文（build/archetype）。
- **输出严格且可执行**：模型必须输出恰好一个下一步命令，且命令必须在 `available_commands` 内。

#### 2.2 非目标（Non-goals）

- **不在本文档中描述 UI/线程/网络等实现细节**：代码实现以 `prompt_engine.py` / `suggestion_generator.py` 为准。
- **不改变通信协议/命令语义**：命令语义以 `CommunicationMod/docs/API_REFERENCE.md` 为准。
- **不在战斗 prompt 中做流派构筑决策**：选牌/商店/休息点等场景再引入构筑知识。

---

### 3. 战斗场景 Prompt 的输入内容（Dynamic Context）规范

本节定义 COMBAT 场景下动态上下文应提供的内容。我们把内容分为：

- **Final / Required**：已确认必须提供/必须移除的内容（v1 定稿）
- **Optional**：可选信息（未来可增减）

#### 3.1 Final / Required：必须移除的内容（v1 定稿）

- **不再传 `combat_state (raw json)`**：避免超长与噪声。
- **不再传 “archetypes / 流派构筑知识”**（当前示例 `battle_prompt.md` 的 `relevant_knowledge.archetypes[...]` 部分）：
  - 原因：战斗回合主要关注“可执行动作”，构筑知识应在选牌/商店等场景使用。

#### 3.2 Final / Required：必须提供的内容（v1 定稿）

- **手牌（Hand）**：
  - 每张牌的 **位置索引（hand position）**（用于 PLAY）
  - 每张牌的 **名字**（来自战斗状态）
  - 每张牌的 **效果描述**（来自 knowledge base）
  - （可选）能量消耗、是否需要目标等元信息（若可从状态获取）
- **玩家状态（Player state）**：
  - 当前能量
  - 当前/最大血量
  - 遗物列表（可简化为名称 + 关键 counter）
  - 药水槽（名称、是否可用/可丢弃、是否需要目标）

#### 3.3 Final / Required：敌人摘要（Monsters summary）（v1 定稿）

战斗中 `PLAY <CardIndex> [TargetIndex]` / `POTION ... [TargetIndex]` 可能需要目标，因此 **必须提供敌人列表摘要**，以确保模型可以输出可执行的 `TargetIndex`。

- **最小字段（Required）**：
  - `index`：0-based
  - `name`
  - `hp`：current/max
  - `block`
  - `intent`：简短字符串（若可用）
- **可选字段（Optional）**：
  - `powers`：简短摘要（若可用）

#### 3.4 Final / Required：其它战斗信息（v1 定稿）

以下信息会显著提升战斗决策质量，v1 中确认为 **必须提供**（允许做“摘要化/限长”以控制 token）：

- **回合信息**：turn number、是否第一回合、已弃牌数等
- **玩家/敌人的 powers/debuffs 摘要**（Strength、Vulnerable、Weak、Poison…）
- **牌堆摘要**：抽牌堆/弃牌堆（只读摘要，建议限长）

#### 3.5 Final（v1 决策）：不启用“限长/预算裁剪”

本版本的目标是优先观察 **在 token 充足** 情况下 LLM 的战斗效果，因此 v1 **不引入**：

- 字符上限 / token 上限
- 卡牌描述截断
- powers/牌堆预览的限条数

同时，为减少重复与提升可读性，仍推荐采用 **结构化去重**（见 5.3 `card_descriptions`）。

#### 3.6 Final（v1 决策）：只提供“本场战斗中生效的 powers”的 description

v1 中 `powers` 使用结构化列表传输（见 5.3）。关于描述字段：

- `power_definitions` 仅包含 **本场战斗中实际出现的 powers** 的描述定义：
  - 玩家 powers：来源于 `combat_state.player.powers`
  - 敌人 powers：来源于 `combat_state.monsters[*].powers`
- 不需要提供“全量 powerlist”的 description（避免无关内容）。
- 若某个 power 在 knowledge base 中未知，则允许仅传 `name/amount`，不提供 `description`。

#### 3.7 Final（v1 新增）：history_command（同一 turn 的最近操作）

为减少同一回合内重复试错导致的“失忆”，在 COMBAT prompt 中新增 `history_command` 区块：

- **内容**：仅记录 **LLM 建议** 的最终输出（`action` + `reason`）
- **窗口**：只保留 **最近 5 条**
- **清空规则**：当 **turn 发生变化**时清空（实现上会 best-effort 读取 `game_state.turn` 或 `game_state.combat_state.turn`）
- **格式**：JSON 列表（例如）：

```json
[{"action":"PLAY 1","reason":"..."}]
```

---

### 4. 战斗场景 Prompt 的输出规范

#### 4.1 输出格式（严格）

模型必须返回 **且仅返回** 一个 JSON 对象：

```json
{"action": "<COMMAND>", "reason": "<SHORT_REASON>"}
```

- `action`：必须是一个合法命令文本（canonical command text），且必须属于 `available_commands`（忽略大小写比较）。
- `reason`：极短理由（建议 1 句），不得包含任何可执行命令的“伪装内容”。

#### 4.2 “只输出一个下一步命令”

- 每次只建议 **一个** next command（例如只输出一次 `PLAY ...` 或 `END` 等）。
- 不输出命令列表、不输出多步规划（规划可写在 reason，但必须保持极短，并且不能夹带额外命令）。

---

### 5. 最终 Prompt 模板（Draft）

> 说明：这里是 **模板草案**，用于后续实现时直接拼接生成 prompt。
> - Static 部分：尽可能稳定、短、强约束
> - Dynamic 部分：结构化、只给必要信息
> - 本草案会在后续 review 中迭代收敛

#### 5.1 Static Instructions（KV-cache friendly, Draft）

```text
You are controlling the player in Slay the Spire.
You must suggest exactly ONE next command.

Output format (strict):
Return ONLY a JSON object: {"action": "<COMMAND>", "reason": "<SHORT_REASON>"}.
Do NOT include markdown code fences.

Combat goals (in priority order):
1) Do NOT let your HP become 0. You must defeat ALL enemies in this combat.
2) Under goal (1), preserve HP as much as reasonable, EXCEPT in boss fights where trading HP for winning is acceptable.
3) Each turn you have limited Energy. Playing cards consumes Energy; plan around Energy and legality.
4) Block prevents incoming attack damage, but remaining Block is lost at the start of your next turn.

Rules:
- Only use commands that appear in available_commands (case-insensitive).
- Always output one command from available_commands (no "unsure" responses).
- Use WAIT only when an error/inconsistency/missing required context prevents choosing a valid command. In that case set reason to start with "ERROR:".

COMBAT guidance:
- If PLAY is available, you may PLAY one card by its hand index (1-based).
- If the card requires a target, include TargetIndex (0-based).
- If the card does NOT require a target, you may use `PLAY <CardIndex>` without TargetIndex.
- If END is available and you do not want to play a card or use a potion this turn, END.
```

#### 5.2 Command Specs（COMBAT 场景允许的命令说明，v1）

当前 `battle_prompt.md` 列举了较多命令（START/CHOOSE/KEY/CLICK/STATE 等），但 COMBAT 场景中我们只保留“回合内决策”相关命令。

- **Final / Allowed（v1）**：在 COMBAT prompt 的“命令说明”中只保留：
  - `PLAY <CardIndex> [TargetIndex]`
  - `END`
  - `POTION <use|discard> <PotionSlot> [TargetIndex]`
  - `WAIT`

- **Final / Disallowed（v1）**：
  - 在 COMBAT 场景 **不使用** `KEY` / `CLICK`（即使它们出现在 `available_commands` 中）。
  - 在 COMBAT 场景 **不使用** `STATE`（即使它出现在 `available_commands` 中）。

> 说明：COMBAT 场景的兜底命令统一使用 `WAIT`。

#### 5.3 Dynamic Context（结构与字段）

```yaml
history_command:
  # v1 Final:
  # - json list, latest 5 suggestions within the same turn
  # - each entry: {action, reason}
  # - cleared when turn changes
  <json list>

scene: COMBAT
screen_type: <string>
ready_for_command: <bool>
in_game: <bool>
available_commands: <comma-separated list>

turn:
  number: <int>
  is_first_turn: <bool|optional>
  cards_discarded_this_turn: <int|optional>

power_definitions:
  # v1 Final:
  # - Provide ONLY the descriptions for powers that are actually present in this combat
  #   (union of player.powers[].name and monsters[*].powers[].name).
  # - Source: knowledge base (e.g. "Vulnerable" -> template with X).
  # - Optional when there are no powers, or when KB is unavailable.
  <PowerName>: <string>

player:
  class: <IRONCLAD|SILENT|DEFECT|WATCHER>
  hp: <current>/<max>
  block: <int>
  energy: <int>
  powers:
    # v1 Final: structured list
    - name: <string>
      amount: <int|optional>        # some powers may not have amount
      description: <string|optional> # from power_definitions with X substituted, if available; omit if unknown
  relics:
    - name: <string>
      counter: <int|optional>
  potions:
    - slot: <0-based index>
      name: <string>
      can_use: <bool>
      can_discard: <bool>
      requires_target: <bool>

hand:
  # CardIndex for PLAY is 1-based hand position (per mod spec)
  - card_index: 1
    name: <string>
    cost: <int|optional>
    requires_target: <bool|optional>
    playable: <bool|optional>
    # Use card_descriptions[name] for the full description (dedup by name)

card_descriptions:
  # Deduplicated map to reduce repeated text for duplicate cards in hand.
  # Source: knowledge base
  <CardName>: <string>

monsters:
  - index: 0
    name: <string>
    hp: <current>/<max>
    block: <int>
    intent: <string|optional>
    powers:
      # v1 Final: structured list
      - name: <string>
        amount: <int|optional>
        description: <string|optional> # from power_definitions if available; omit if unknown

piles:
  # v1 Final: structured piles with optional previews
  draw_pile:
    size: <int>
    preview: <list|optional>        # recommended when available
      - name: <string>
        count: <int|optional>
  discard_pile:
    size: <int>
    preview: <list|optional>
      - name: <string>
        count: <int|optional>
  exhaust_pile:
    size: <int|optional>
    preview: <list|optional>
      - name: <string>
        count: <int|optional>
```

#### 5.4 禁止内容（Explicitly forbidden in COMBAT prompt）

- 不传整段 `combat_state` raw json
- 不传构筑流派长文（archetypes/build explanations）

---

### 6. 校验清单（Checklist, Draft）

用于实现/调试时检查 prompt 是否满足“短、稳、可执行”：

- **命令集合**：`action` ∈ `available_commands`
- **索引规则**：
  - `PLAY` 的 `CardIndex`：1-based（特殊规则 0=第10张，仅在确实需要时使用）
  - `TargetIndex`：0-based，且只在牌/药水需要目标时出现
- **战斗信息完整性**：
  - hand 中每张牌都有可读描述（来自 knowledge base）
  - （若纳入 monsters）monsters index 连续且与 TargetIndex 对应
- **保底策略**：信息不足/不确定时优先 `WAIT`



