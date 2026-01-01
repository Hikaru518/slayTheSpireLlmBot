## Map Prompt（v0.3，实现一致总结）

> 本文档定位：**设计总结 + 代码/模板落点索引**。  
> 原则：以当前实现为准；若文档与代码不一致，以代码为准。

---

### 0. 范围与读者

- **范围**：仅覆盖 `MAP` 场景 prompt 的结构、动态上下文内容、输出协议（v0.3 `action_list`）、以及与代码/模板的对应关系。
- **读者**：需要维护 MAP prompt、排查路线选择输出问题、或扩展 MAP 场景动态字段（例如 `map_summary`）的人。

---

### 1. 权威参考（读这个最不容易踩坑）

- **LLM 输出协议（v0.3）**（权威）：`docs/llm_action_protocol.md`
- **CommunicationMod MAP 字段说明**（权威）：`game_knowledge/communication_mod_protocal/MAP_STATE_SPEC.md`
- **CommunicationMod 全局 state 字段说明**（权威）：`game_knowledge/communication_mod_protocal/STATE_SPEC.md`

> 说明：LLM 输出 JSON 并不是直接写到 stdout 的“命令文本”。Bot 会把 JSON action objects 映射为 CommunicationMod 命令行，再发送给游戏。

---

### 2. Prompt 在项目里怎么“管理/渲染/展示”

#### 2.1 运行时模板（prompts/）

MAP prompt 的静态部分来自运行时模板文件（仓库根目录 `prompts/`）：

- shared static：`prompts/shared/static_instructions.md`
- map static：`prompts/map/static_instructions.md`

模板特性（实现见 `prompt_engine.py` 的 `PromptTemplateLoader`）：

- `{{include: relative/path.md}}`：按“当前文件目录”为基准 include
- `{{var:name}}`：运行时变量替换（例如 `map_protocol_block`）

#### 2.2 渲染入口（PromptEngine）

- **入口**：`prompt_engine.py` → `PromptEngine.render(scene_type, state, knowledge, runtime)`
- **scene 路由**：`scene_type == "MAP"` 时走 `PromptEngine._render_map(...)`
- **拼装规则**：静态指令（KV-cache friendly）在前；动态上下文在后（见 `_build_prompt(...)` 的拼接顺序）

#### 2.3 GUI 如何看到 prompt（LLM Prompt tab）

GUI 的 “LLM Prompt” tab 会展示“当前 state 对应渲染出来的 prompt”，用于调试与人工检查。

---

### 3. MAP prompt 的整体结构（最终输出长什么样）

最终 MAP prompt 是三段拼出来的（按顺序）：

1. **静态指令块（KV-cache friendly）**
   - 来源：`prompts/shared/static_instructions.md` + `prompts/map/static_instructions.md`
   - 包含：v0.3 输出 JSON schema（`action_list`）+ MAP 场景规则 + `MAP_STATE_SPEC.md` 的引用块
2. **Scene 行/目标行**
   - `Scene: MAP` / `Goal: choose the next node/path.`
3. **动态上下文块（NOT cache-friendly）**
   - 关键内容（典型顺序，均在 `=== DYNAMIC CONTEXT ... ===` 下）：
     - `map_nodes (raw json):`（可能截断）
     - `choice_list:`（带 index 的列表）
     - `map_summary (json):`（计算得出的摘要，重点）
     - `state_json (raw, pretty):`（完整 raw state）
     - `relevant_knowledge:`（非 COMBAT 场景默认会附加 knowledge block；可能为空 `{}`）

实现对应：

- `PromptEngine._get_map_static_instructions()`：MAP 静态指令（模板 + 变量注入）
- `PromptEngine._render_map(...)`：追加 `map_nodes / choice_list / map_summary` 后交给 `_build_prompt(...)` 注入 raw state JSON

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

#### 4.2 MAP 下常用 action types

MAP 场景通常使用：

- `CHOOSE`：`{"type":"CHOOSE","choice_index":0}` 或 `{"type":"CHOOSE","choice_name":"x=4"}`
- `WAIT`：当关键信息缺失/不一致时（reason 建议以 `ERROR:` 开头）
- 其他通用类型（如 `STATE`）取决于当下 `available_commands`

> 强烈建议：优先用 `choice_index`（0-based），因为 `choice_list` 的内容可能是 `x=<n>`，而且同一个 `x` 在极端情况下可能映射不唯一；index 选择最明确。

---

### 5. Dynamic Context：`map_summary (json)`（实现一致）

#### 5.1 目的

`game_state.map` 是一个“可能很大、且存在缺失节点”的扁平图。直接喂 raw map 图给模型通常很难做路线权衡。  
因此实现侧会计算一个**紧凑、可比较**的 per-choice 摘要 `map_summary (json)`，帮助模型在多个可选节点之间做决策。

#### 5.2 注入位置与长度护栏

- 注入位置：在 `=== DYNAMIC CONTEXT ... ===` 内，且在 `state_json (raw, pretty):` 之前
- 长度护栏：环境变量 `STS_MAP_SUMMARY_MAX_CHARS`（默认 `4000`）
  - 若超限：会输出一个“omitted due to size limit”的 summary（仍是合法 JSON）

#### 5.3 字段形状（稳定 schema）

顶层：

- `map_summary.choices`：key 为 `choice_list` 的原始字符串（如 `"x=0"`）
- `map_summary.global_warnings`：影响全局的告警（如无法推断 boss depth）

每个 choice 下：

- `start_node`：从 `game_state.screen_state.next_nodes` 映射得到的 `{x,y,symbol}`
- `paths_to_next_checkpoint`：从该 choice 出发到“下一检查点（next checkpoint）”的所有可能路径（列表）
  - 每条 path 是 `{x,y,symbol}` 的数组，包含起点，包含终点 checkpoint
  - checkpoint 定义：**分叉节点**（children > 1）或**boss fight**
  - 若起点本身已经是 checkpoint：这里的“next checkpoint”指 **起点之后遇到的第一个 checkpoint**（不会返回只包含起点的 path）
  - `symbol` 可能为空字符串 `""`（当该节点未被 `game_state.map` 发出）
  - 出于 token 预算：默认限制 `max_paths_per_choice=50`、`max_depth=50`，超限会在 `warnings` 中标注 `truncated`
- `nearest_specials`：到最近特殊节点的**最短步数（边数）**（BFS）
  - keys：`rest/chest/shop/elite`
  - `null` 表示：未在搜索范围/已知节点中找到
- `to_boss_max_counts`：到 boss（推断目标）任意路径上的**最大计数**
  - keys：`elites/monsters/events/shops/rests`
  - `null` 表示：不可达/未知（通常是 map 发出的节点不完整导致）
- `warnings`：该 choice 的数据质量告警（会做截断，防止 prompt 过长）

实现落点：

- 计算：`map_summary.py` → `build_map_summary(game_state)`
- 注入：`prompt_engine.py` → `PromptEngine._render_map(...)`

#### 5.4 示例（来自 debug/state_example_MAP.json）

下面为 `debug/state_example_MAP.json` 计算得到的 `map_summary`（节选，完整 JSON 可在运行时查看）：

```json
{
  "map_summary": {
    "choices": {
      "x=0": {
        "start_node": {"x": 0, "y": 0, "symbol": "M"},
        "paths_to_next_checkpoint": [
          [{"x": 0, "y": 0, "symbol": "M"}, {"x": 1, "y": 1, "symbol": "?"}]
        ],
        "nearest_specials": {"rest": 5, "chest": 8, "shop": 7, "elite": 5},
        "to_boss_max_counts": {"elites": 3, "monsters": 8, "events": 5, "shops": 1, "rests": 4},
        "warnings": []
      }
    },
    "global_warnings": []
  }
}
```

---

### 6. Dynamic Context：`map_nodes` / `choice_list` / `state_json (raw, pretty)`

#### 6.1 map_nodes（raw json, truncated）

MAP prompt 仍会包含 `map_nodes (raw json):`，用于保留完整图信息（即使模型不一定全部用到）。  
当前实现对该段做了**字符截断**（避免过长）。

#### 6.2 choice_list（可执行选择集合）

`choice_list` 是“当前可执行”的选择集合；与 `CHOOSE` 的 `choice_index` 一一对应（0-based）。  
对于 MAP，choice 通常形如 `"x=<n>"`（注意：只编码 x，不含 y），需结合 `screen_state.next_nodes` 或 `map_summary.start_node` 解释。

#### 6.3 state_json（raw, pretty）

`state_json (raw, pretty):` 是完整的 CommunicationMod state（pretty print）。  
它是调试与兜底信息：当结构化摘要不足或出现 mismatch 时，模型仍可回退到 raw state 作判断。

---

### 7. 关键设计决策与后续扩展点

#### 7.1 为什么同时提供 raw map 与 map_summary

- `map_summary`：可比较、可直接用于决策（更短、更结构化）
- `state_json` / `map_nodes`：保留完整信息、方便 debug，处理 edge cases（例如缺失节点/特殊符号/Mod 扩展）

#### 7.2 后续可扩展（未实现）

- **ranking/score**：在 `map_summary` 上再输出一个 `ranked_choices` 或 per-choice `score/why`（更强约束）
- **裁剪 map_nodes**：只给局部子图（例如从 next_nodes 往上 N 层），进一步压缩 token
- **将 warnings 更结构化**：目前是字符串列表；可升级为 code+message 结构以利于解析/统计

