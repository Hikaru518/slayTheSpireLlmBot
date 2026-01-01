## Combat Reward Prompt（v0.3，实现一致总结）

> 本文档定位：**设计总结 + 代码/模板落点索引**。  
> 原则：以当前实现为准；若文档与代码不一致，以代码为准。

---

### 0. 范围与读者

- **范围**：仅覆盖 `COMBAT_REWARD` 场景 prompt 的结构、动态上下文内容（尤其 `reward_history`）、输出协议（v0.3 `action_list`）、以及与代码/模板的对应关系。
- **读者**：需要维护奖励结算流程（战斗奖励、卡牌奖励）、排查 reward 选择输出问题、或扩展 reward-flow 动态字段的人。

---

### 1. 权威参考（读这个最不容易踩坑）

- **LLM 输出协议（v0.3）**（权威）：`docs/llm_action_protocol.md`
- **CommunicationMod 全局 state 字段说明**（权威）：`game_knowledge/communication_mod_protocal/STATE_SPEC.md`

> 说明：`COMBAT_REWARD` 的核心决策（选择哪个 reward / 是否 proceed）主要依赖 `state_json` 里的 `available_commands`、`game_state.choice_list`、以及 `game_state.screen_state` 中的 rewards 结构（以实际 state 为准）。

---

### 2. Prompt 在项目里怎么“管理/渲染/展示”

#### 2.1 运行时模板（prompts/）

`COMBAT_REWARD` prompt 的静态与动态小模板来自：

- shared static：`prompts/shared/static_instructions.md`
- combat_reward dynamic snippet：`prompts/combat_reward/history_suggestions.md`

模板特性（实现见 `prompt_engine.py` 的 `PromptTemplateLoader`）：

- `{{include: relative/path.md}}`：按“当前文件目录”为基准 include
- `{{var:name}}`：运行时变量替换（本场景用到：`reward_history_json`）

#### 2.2 渲染入口（PromptEngine）

- **入口**：`prompt_engine.py` → `PromptEngine.render(scene_type, state, knowledge, runtime)`
- **scene 路由**：`scene_type == "COMBAT_REWARD"` 时走 `PromptEngine._render_combat_reward(...)`
- **拼装规则**：静态指令（KV-cache friendly）在前；动态上下文在后（见 `_build_prompt(...)` 的拼接顺序）

#### 2.3 reward_history 的来源（SuggestionGenerator）

`reward_history` 不是来自游戏原始 state，而是 bot 的运行时滚动记忆：

- 缓冲区：`suggestion_generator.py` → `RewardFlowHistoryBuffer`
- 覆盖场景：`COMBAT_REWARD` 与 `CARD_REWARD`
- 重置规则（实现一致）：离开 reward screens（scene 不在 `{COMBAT_REWARD, CARD_REWARD}`）或 floor 改变时清空
- 注入方式：`SuggestionGenerator.render_prompt(...)` / `request_suggestion(...)` 将 `runtime["reward_history"] = ...` 传给 `PromptEngine`

#### 2.4 如何离线查看 prompt（debug 工具）

可用 `debug/render_llm_input.py` 渲染某个 state 文件对应的完整 prompt：

```bash
.venv\Scripts\python.exe debug\render_llm_input.py debug\state_example_COMBAT_REWARD.json
```

仓库内示例 state：

- `debug/state_example_COMBAT_REWARD.json`
- `debug/state_example_COMBAT_REWARD_COMPLETE.json`

---

### 3. COMBAT_REWARD prompt 的整体结构（最终输出长什么样）

最终 `COMBAT_REWARD` prompt 是按如下顺序拼出来的：

1. **静态指令块（KV-cache friendly）**
   - 来源：`prompts/shared/static_instructions.md`
   - 包含：v0.3 输出 JSON schema（`action_list`）、通用 action types、严格 key 约束等
2. **Scene 行/目标行**
   - `Scene: COMBAT_REWARD`
   - `Goal: choose rewards (cards/relics/potions/gold) and proceed.`
3. **动态上下文块（NOT cache-friendly）**
   - 典型顺序（均在 `=== DYNAMIC CONTEXT ... ===` 下）：
     - `reward_history (reward flow; ...)`（json list，来自 runtime）
     - `choice_list:`（带 index 的列表，来自 `game_state.choice_list`）
     - `state_json (raw, pretty):`（完整 raw state）
     - `relevant_knowledge:`（KnowledgeBase 生成的知识块；可能为空 `{}` 或 `N/A`）

实现对应：

- `PromptEngine._render_combat_reward(...)`：拼接 `reward_history` + `choice_list`
- `PromptEngine._build_prompt(...)`：追加 `state_json` + `relevant_knowledge`

---

### 4. 输出协议（v0.3：action_list）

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

#### 4.2 COMBAT_REWARD 下常用 action types（以 available_commands 为准）

本场景通常会用到：

- `CHOOSE`：选择某个 reward/按钮（优先 `choice_index`，0-based）
- `PROCEED` / `CONFIRM` / `RETURN` / `LEAVE` / `CANCEL` / `SKIP`：根据当前 UI/Mod 状态决定
- `WAIT`：当信息缺失或状态不一致无法安全选择时
- `STATE`：需要刷新状态时（仅当 `available_commands` 含 `state`）

> 注意：最终能否执行取决于 `available_commands`（SuggestionGenerator 会对 action_list 做校验）。

---

### 5. Dynamic Context：`reward_history`（核心差异点）

#### 5.1 目的

奖励结算常出现“多屏幕/多步”流程（例如：`COMBAT_REWARD` → 选择 card → 进入 `CARD_REWARD` → 选择/跳过 → 回到 `COMBAT_REWARD` → proceed）。  
为了避免 LLM 在 reward-flow 中重复选择、或丢失刚刚做过的选择，prompt 会注入一个小的滚动历史：

- `reward_history`：reward-flow 内最近几次 LLM 建议（字符串形式，如 `"CHOOSE 2"`、`"PROCEED"`）+ 对应 reason

#### 5.2 形状

来自 `prompts/combat_reward/history_suggestions.md`：

- 标题：`reward_history (reward flow; latest LLM suggestions; json list):`
- 内容：一个 JSON list（默认最多 5 条），每条为 `{action, reason}`

#### 5.3 使用建议（对模型的隐含约束）

- 优先查看 `reward_history` 判断“刚刚是否已经拿过某个 reward / 是否已经进入过 card 选择”
- 再用当前 `choice_list` + `state_json.game_state.screen_state` 做当下的合法动作决策

---

### 6. Dynamic Context：`choice_list` / `state_json (raw, pretty)` / `relevant_knowledge`

#### 6.1 choice_list（可执行选择集合）

`choice_list` 在 `COMBAT_REWARD` 下通常代表“当前可点的 reward 选项/按钮”，与 `CHOOSE.choice_index` 一一对应（0-based）。  
实现会把它渲染成带 index 的列表，便于模型稳定引用。

#### 6.2 state_json（raw, pretty）

`state_json` 是完整 CommunicationMod state，包含：

- `available_commands`：本帧可执行命令集合（校验依据）
- `game_state.screen_state`：reward 详情（例如 rewards 列表、卡牌/金币/药水/遗物等信息；以实际 state 字段为准）
- 其他全局信息（hp/gold/floor/deck/relics/potions 等）

当 `choice_list` 信息不足以判断收益时，应回退使用 `state_json.game_state.screen_state`。

#### 6.3 relevant_knowledge

与 `COMBAT` 不同：`COMBAT_REWARD` 默认会附加 KnowledgeBase 的 `relevant_knowledge`（如果配置了 KB），用于解释奖励中出现的 card/relic/potion 名称与效果。

---

### 7. 关键设计决策与后续扩展点

#### 7.1 为什么要有 reward_history（而不是只靠 raw state）

- raw state 是“当前一帧”的 UI 信息，无法表达“刚刚模型已经选择了什么”
- reward-flow 可能跨多个 screen_type；`reward_history` 提供最小必要记忆，减少重复选择与来回震荡

#### 7.2 后续可扩展（未实现）

- **结构化 reward 摘要**：类似 `MAP` 的 `map_summary`，为 reward 提供 `reward_summary (json)`（例如：金币数量、遗物稀有度、卡牌评分/协同点、药水槽位压力）
- **更强的流程约束**：例如当 `screen_state.rewards` 为空时，建议优先 `PROCEED`（若可用），并在 prompt 中明确该规则
- **把 reward_history 结构化**：由 `{action, reason}` 升级为 `{scene, action, picked_item_id, reason}`，减少歧义

