## Combat Prompt（v0.3，实现一致总结）

> 本文档定位：**设计总结 + 代码/模板落点索引**。  
> 原则：以当前实现为准；若文档与代码不一致，以代码为准。

---

### 0. 范围与读者

- **范围**：仅覆盖 `COMBAT` 场景 prompt 的结构、动态上下文内容、输出协议（v0.3 `action_list`）、以及与代码的对应关系。
- **读者**：需要维护 prompt、排查 LLM 输出问题、或扩展战斗场景动态字段/知识注入的人。

---

### 1. 权威参考（读这个最不容易踩坑）

- **CommunicationMod 命令语义**（权威）：`CommunicationMod/docs/API_REFERENCE.md`
- **LLM 输出协议（v0.3）**（权威）：`docs/llm_action_protocol.md`

> 说明：LLM 输出 JSON 并不是直接写到 stdout 的“命令文本”。Bot 会把 JSON action objects 映射为 CommunicationMod 命令行，再逐条发送。

---

### 2. Prompt 在项目里怎么“管理/渲染/展示”

#### 2.1 运行时模板（prompts/）

COMBAT prompt 的静态部分来自运行时模板文件（仓库根目录 `prompts/`）：

- shared static：`prompts/shared/static_instructions.md`
- combat static：`prompts/combat/static_instructions.md`
- combat history：`prompts/combat/history_command.md`

模板特性（实现见 `prompt_engine.py` 的 `PromptTemplateLoader`）：

- `{{include: relative/path.md}}`：按“当前文件目录”为基准 include
- `{{var:name}}`：运行时变量替换（例如 `history_commands_json`、`gameplay_knowledge_block`）

#### 2.2 渲染入口（PromptEngine）

- **入口**：`prompt_engine.py` → `PromptEngine.render(scene_type, state, knowledge, runtime)`
- **scene 路由**：`scene_type == "COMBAT"` 时走 `PromptEngine._render_combat(...)`
- **拼装规则**：静态指令（KV-cache friendly）在前；动态上下文在后（见 `_build_prompt(...)` 的拼接顺序）

#### 2.3 GUI 如何看到 prompt（LLM Prompt tab）

GUI 的 “LLM Prompt” tab 会展示“当前 state 对应渲染出来的 prompt”：

- `SuggestionGenerator.render_prompt(state)` 同步渲染 prompt（不触发 LLM 请求）
- `ui/main_window.py` 在 Refresh 时调用上面方法，并把 prompt 写入
- `ui/state_view.py` 的 `StateView.set_prompt(...)` 负责更新 tab 内容

---

### 3. COMBAT prompt 的整体结构（最终输出长什么样）

最终 COMBAT prompt 是三段拼出来的（按顺序）：

1. **COMBAT 静态指令块**（KV-cache friendly）  
   - 来源：`prompts/combat/static_instructions.md`  
   - 注入变量：`{{var:gameplay_knowledge_block}}`（由 `PromptEngine` 读取 `game_knowledge/gameplay/*.md` 聚合生成）
2. **动态上下文块**（NOT cache-friendly）  
   - 关键内容：`history_command` + `state_json (raw, pretty)`
3. **说明**：COMBAT 场景 **不附加**通用的 `relevant_knowledge:` 文本块  
   - 当前实现为“只喂 state”：COMBAT 不注入 KnowledgeBase 的卡牌/Power 描述（见 7 节）

实现对应：

- `PromptEngine._get_combat_static_instructions()`：静态指令（模板 + 变量注入）
- `PromptEngine._render_combat(...)`：拼装 `history_command` 并交给 `_build_prompt(...)` 注入 raw state JSON

---

### 4. 输出协议（v0.3：InstructionList / action_list）

#### 4.1 顶层输出（严格 JSON）

模型必须输出 **且仅输出** 一个 JSON 对象：

- 必须且只包含两个 key：`action_list`、`reason`
- 不得输出 markdown codefence
- 不得输出任何额外文本

形状：

```json
{"action_list":[{"type":"WAIT"}],"reason":"..."}
```

权威协议：`docs/llm_action_protocol.md`

#### 4.2 COMBAT 下支持的 action types（最小集）

COMBAT static 模板里约束的核心 action types：

- `PLAY`：必须用 `card_uuid`（可选 `target_index`）
- `END`
- `WAIT`（可选 `frames`）
- `POTION`（`mode` + `slot`，可选 `target_index`）

> 重要：**不要用 hand index** 直接做 `PLAY <CardIndex>` 规划，因为多步执行时手牌位置会漂移。v0.3 要求模型输出 `card_uuid`，由 bot 在执行时再映射到当前手牌索引。

#### 4.3 校验与安全护栏（实现行为）

实现侧（`suggestion_generator.py`）会做严格 JSON parse + schema 校验 + 与 `available_commands` 的一致性检查：

- parse 失败 / 校验失败 → `errors` 非空 → **不得 auto-run 盲打**
- `PLAY.card_uuid` 在当前手牌快照找不到 → 视为无效（防止“凭空出牌”）

---

### 5. Dynamic Context：raw `state_json (raw, pretty)`

当前实现的 COMBAT 动态上下文采用 **完整 raw state JSON**：

- 以 `state_json (raw, pretty):` 作为标题行
- 紧随其后为 `state` 的 pretty-printed JSON（top-level payload，包含 `ready_for_command/in_game/available_commands/game_state/...` 等）

权威字段参考：

- `game_knowledge/communication_mod_protocal/STATE_SPEC.md`
- `game_knowledge/communication_mod_protocal/STATE_SCHEMA.json`

---

### 6. history_command（同一 turn 的最近建议）

#### 6.1 目的

同一回合内 LLM 可能因为 state 细微变化/验证失败而多次尝试，history 的作用是减少“同回合重复试错导致的失忆”。

#### 6.2 数据来源与清空规则（实现一致）

- 来源：`turn_history.py` 的 `TurnHistoryBuffer(max_entries=5)`
- （v0.4 Turn Memory）默认上限建议为 `TurnHistoryBuffer(max_entries=15)`
- 清空规则：turn 变化时清空（best-effort 从 `game_state.turn` 或 `game_state.combat_state.turn` 提取）

#### 6.3 entry 形状

history 是一个 JSON 列表；每条通常包含：

- `action`：用于展示的摘要字符串  
  - 注意：为了避免 hand index 漂移，`PLAY` 往往会被记录成 `PLAY_UUID <uuid>`
- `reason`
- `card`（可选）：当 action 是 PLAY/PLAY_UUID 且能从当时 state 解析到时，会附带 `{index,name,uuid}`

模板落点：`prompts/combat/history_command.md`

---

### 7. COMBAT 的知识注入策略（KnowledgeBase）

当前版本的 COMBAT prompt 策略为：**只喂 raw state JSON**，不把 KnowledgeBase 查询结果注入 prompt。

实现落点：`PromptEngine._render_combat(...)` 调用 `_build_prompt(..., include_knowledge_block=False)`，因此不会附加通用 `relevant_knowledge:` block。

> 如果后续希望在“raw state”基础上再加入 KB（例如卡牌文本、power 解释），建议显式新增一个单独 block（例如 `kb_context:`），避免混淆“游戏 state”与“外部知识”。

---

### 8. 关键设计决策与迁移说明（对比 v0.1 Draft）

#### 8.1 单命令输出 → v0.3 action_list

历史 Draft 倾向于让模型输出 `{"action":"PLAY 1","reason":"..."}`。  
当前实现升级为 v0.3：`{"action_list":[{...}, ...], "reason":"..."}`，并通过严格 JSON parse + schema 校验降低解析与执行风险。

#### 8.2 hand index → uuid（避免 index drift）

多步执行时，出牌会导致手牌位置变化；如果模型输出 `PLAY 1` 之类的 index，后续动作很容易对不上牌。  
所以 v0.3 在 COMBAT 下要求模型输出 `PLAY.card_uuid`，bot 在执行时把 uuid 映射到当下手牌索引。

#### 8.3 history_command 的 action 表示变化

为支持 uuid 方案，history 里的 `action` 可能是 `PLAY_UUID ...`（展示串），并可带 `card` 元信息辅助理解。

#### 8.4 `gameplay_knowledge_block` 的权衡（长度 vs 稳定）

当前 COMBAT static 模板会注入 `{{var:gameplay_knowledge_block}}`（来自 `game_knowledge/gameplay/*.md` 的引用聚合）。  
这能提供通用规则参考，但会增加静态前缀长度。是否继续保留/裁剪属于后续迭代项，以实际战斗效果与 token 预算为准。

#### 8.5 Dynamic Context 形态变更：structured → raw state

当前实现已不再输出 COMBAT 的结构化 `combat_context`，而是统一在动态上下文中提供 `state_json (raw, pretty)`。

这是一项破坏性变更：文档与调试方式都应以 raw state 为准。
