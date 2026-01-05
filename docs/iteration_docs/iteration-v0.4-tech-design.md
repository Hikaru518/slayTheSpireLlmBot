---
title: "Iteration v0.4 Tech Design - Prompt v0.4 Migration"
created: "2026-01-03"
status: draft
---

> **文档定位**：v0.4 的 prompt 实现策略迁移任务拆解（Milestones / Task Breakdown）。  
> **目标模板**：`docs/iteration_docs/llm_prompt_template.md`（以此为准）。  
> **破坏性变更**：不兼容 v0.3 输出（不再接受 `action_list`），直接切到 v0.4 `action+reason+plan`。  

---

## 1. 背景与目标

当前实现（v0.3）在代码层面主要表现为：
- `PromptEngine`（`prompt_engine.py`）按 scene 分散渲染，模板资产分散在 `prompts/**.md`。
- `SuggestionGenerator`（`suggestion_generator.py`）严格解析 v0.3：`{"action_list":[...],"reason":"..."}`（`SuggestionResultV03`）。
- 记忆/历史（per-turn / reward-flow / shop-flow）存在，但 schema 不统一，且没有 v0.4 的 `plan/last_plan/room_history` 结构化闭环。

v0.4 的目标是把 prompt 与输出协议升级为统一模板，并引入跨轮次连贯性的 plan：
- **输出格式**：严格 JSON `{"action": <ACTION_OBJECT>, "reason": "...", "plan": "..."}`（单个 action）
- **Prompt 结构**：固定顺序的统一模板 + 动态注入（scene/static、knowledge、memory、state、state_spec）
- **知识注入**：全 scene 注入 relevant knowledge；额外注入 character knowledge；COMBAT 注入结构化 combat knowledge JSON
- **记忆注入**：统一 room_history 条目 schema，并把上一轮 plan 注入为 last_plan

---

## 2. 关键变更点（v0.3 → v0.4）

### 2.1 输出协议：action_list → action + plan
- v0.3：模型可返回多条动作 `action_list`（包含 END 等），代码侧需要循环执行/等待 state。
- v0.4：**每次只返回一个 action**，并输出 `plan` 作为“未来几步计划”，由系统保存并在下一轮注入 `last_plan`。
- 影响面：解析器、校验器、UI 展示、trace schema、历史记录/记忆写入。

### 2.2 Prompt 结构统一（以模板为准）
- 统一模板（见 `docs/iteration_docs/llm_prompt_template.md`）要求区块顺序：STATIC → GLOBAL → SCENE → RELEVANT → MEMORY → STATE → SPEC → WHAT YOU NEED TO DO。
- 当前 `PromptEngine` 仍以“scene render 拼字符串”为主，需要迁移到“统一模板渲染 + 变量注入”的策略。

### 2.3 Knowledge 分层（v0.4 三块）
- `relevant_knowledge`（text）：基于 state 的实体抽取，跨 scene 注入（cards/relics/potions，必要时包含 powers）。
- `character_knowledge`（text）：基于 `game_knowledge/archetypes/*.json` 的角色流派/构筑建议，独立区块注入（不混在 relevant_knowledge）。
- `combat_knowledge_json`（json，仅 COMBAT）：当前手牌卡牌效果 + 当前战斗 powers 定义（结构化 JSON，便于精确推理）。

### 2.4 Memory：room_history + last_plan
- `room_history`：统一为 JSON 列表，元素 shape：`{scene, action, reason, plan}`（最近 N 条，顺序在实现中固定）。
- `last_plan`：上一次 LLM 输出的 plan（字符串），用于下一次提示“我们的计划是什么”。

### 2.5 Global Memory：map_summary（persisted, refresh on floor change）
- `map_summary`：作为 **global memory**（类似 `deck_summary`），在一次计算后会被缓存并在 **所有 scene** 的 prompt 中复用，用于跨场景决策（例如在 EVENT/SHOP/REST 也参考地图路径规划）。
- **刷新规则**：当 `game_state.floor` 发生变化（或 `act` 变化）时，重新计算并更新缓存；同一 floor 内的其它 scene 复用该缓存。
- **存储与注入 shape（按实现）**：
  - 注入到 `{{var:map_summary}}` 的是一个 JSON 文本（pretty printed），结构为：
    - `{"floor": <int>, "act": <int|null>, "map_summary": <build_map_summary(gs) output>}`
  - 备注：`build_map_summary(gs)` 的输出本身可能包含 `map_summary` key，因此最终可能出现双层 `map_summary`（例如 `"map_summary": {"map_summary": {...}}`），这是当前实现的原样封装。

---

## 3. 实现策略概览（数据流）

```mermaid
flowchart TD
  State[CommunicationMod_State_JSON] --> Entities[Entity_Extraction]
  Entities --> KB[KnowledgeBase_Query]
  KB --> KnowledgeBlocks[Relevant_Character_Combat_Knowledge]
  State --> Memory[RoomHistory_LastPlan_MapSummary_DeckSummary]
  State --> Spec[StateSpec_ByScene]
  KnowledgeBlocks --> Render[Prompt_Render_v0.4_Template]
  Memory --> Render
  Spec --> Render
  Render --> LLM[LLM_Call]
  LLM --> Parse[Parse_Strict_v0.4_JSON]
  Parse --> Validate[Validate_Action_Against_AvailableCommands]
  Validate --> Execute[Execute_One_Action]
  Execute --> Persist[Append_RoomHistory_Save_LastPlan_Trace_UI]
  Execute --> NextState[Wait_Next_State]
```

---

## 4. 任务拆解（Milestones / Task Breakdown）

本节的目标是把 v0.4 的实现拆成“**可按顺序交付**”的小任务，每个任务都有明确交付物与最小验收点。风格参考 v0.3 的 `## 6`。

### 4.1 拆解原则

- **小步可交付**：每个任务完成后应能跑通最小闭环（即使功能不完整，也可观察/可回滚）。  
- **先底座后体验**：优先落地解析/注入/trace 的底座，再做 UI 优化与 prompt 资产细化。  
- **严格协议优先**：v0.4 strict JSON（action/reason/plan）与 action 校验必须先于“提示词优化”。  
- **可观察性优先**：prompt/parsed/plan/room_history 必须可在 trace 与 GUI 中查看，否则难以迭代。  
- **单并发假设不破坏**：保持“单 in-flight”模型调用（当前 `SuggestionGenerator` 约束），避免引入并发关联复杂化。  

### 4.2 任务概览表（按顺序）

| Task ID | 任务名称 | 对应目标/功能点 | 主要交付物（示例） | 最小验收点 |
|---|---|---|---|---|
| V4-T1 | v0.4 Prompt 统一模板落地 | Template-first PromptEngine | 统一模板渲染入口；变量注入清单对齐模板 | 任一 scene 能渲染出“区块顺序正确”的 prompt（占位变量已替换） |
| V4-T2 | Scene 静态指令注入统一 | `scene_static_instructions` | `prompts/{scene}/static_instructions.md` 对齐 v0.4；按 scene 注入 | COMBAT/MAP/GRID/SHOP_SCREEN/REWARD 等均能注入对应 scene block |
| V4-T3 | STATE_SPEC 按 scene 注入 | `state_spec` | 从 `game_knowledge/communication_mod_protocal/*_STATE_SPEC.md` 选择注入；缺失兜底 | 不同 screen_type 下 prompt 中出现对应 spec（且不会因缺文件崩溃） |
| V4-T4 | Knowledge 分层注入（3 块） | relevant/character/combat | `relevant_knowledge`（全 scene），`character_knowledge`（全 scene），`combat_knowledge_json`（仅 COMBAT） | COMBAT 也有 relevant+character；combat_knowledge_json 可解析为 JSON |
| V4-T5 | Memory v0.4：room_history + last_plan | 连贯性/可追溯 | room_history 存储结构；保存 last_plan；注入到 prompt | 连续两轮：第二轮 prompt 能看到第一轮 plan（last_plan）与 room_history 追加 |
| V4-T6 | v0.4 输出解析与校验（strict） | Parser/Validator | 新 `SuggestionResultV04`；严格 keys；action schema + available_commands 校验 | 非 strict 输出被拒绝并产生 errors；合法输出可执行 |
| V4-T7 | 单 action 执行与等待策略对齐 | 执行闭环 | 只执行一个 action；执行后等待新 state；异常兜底 | 不会连发命令；每条动作后都等待新 state；trace step_id 单调递增 |
| V4-T8 | Trace schema 升级（含 plan） | 可回放/诊断 | `instructions_parsed` payload 更新为 v0.4；记录 plan 等 | trace 可还原每步 action+reason+plan |
| V4-T9 | GUI 展示升级（Prompt/History/Plan） | 可观察性 | 历史展示 action/reason/plan；提示 last_plan/room_history | GUI 可查看 prompt、上一轮 plan、近 N 条 room_history |
| V4-T10 | Prompt 资产与 Patches/Global Knowledge 对齐 | 提示词质量 | shared/global/patches 区块补齐并去 hardcode | 模板变量齐全；无需硬编码 fallback 即可跑通 |
| V4-T11 | 自动化测试与回归用例更新 | 稳定性 | 更新/新增单测（渲染/解析/trace/GUI 轻量） | `pytest` 通过且覆盖 v0.4 schema 核心路径 |

### 4.3 逐任务详细说明

> 说明：本小节写“实现要点 + 影响文件 + 验收方法”。文件名为示例，最终以实现时的实际落点为准。

#### V4-T1：v0.4 Prompt 统一模板落地

- **目标**：PromptEngine 从“scene 拼接”迁移到“统一模板渲染 + 变量注入”的实现策略，对齐模板的区块顺序与变量清单。
- **实现要点**：
  - 新增一个“顶层模板”（建议落在 `prompts/template_v0.4.md` 或等价位置），使用现有 `PromptTemplateLoader` 的 `include/var` 机制。
  - 在 `PromptEngine.render(...)` 内部统一走该模板，scene 仅提供 `scene_static_instructions` / `scene_goal` 等变量。
  - 保持 KV-cache 友好：静态块（STATIC/GLOBAL/PATCHES）尽量不随 state 变化。
- **影响文件（示例）**：
  - `prompt_engine.py`
  - `prompts/**`（新增/调整模板文件）
- **最小验收点**：
  - 任意输入 state，在 MAP/COMBAT 等 scene 下能渲染出 v0.4 模板结构（包含各区块标题/内容，且变量已替换为非占位符）。

#### V4-T2：Scene 静态指令注入统一（scene_static_instructions）

- **目标**：所有 scene 的静态指令从 `prompts/{scene}/static_instructions.md` 统一渲染并注入到模板中的 `{{var:scene_static_instructions}}`。
- **实现要点**：
  - scene 目录覆盖：`combat/ map/ grid/ shop_screen/ combat_reward/ card_reward/ ...`（对照 CommunicationMod screen_type）。
  - scene block 内容“只写静态策略与规则”，避免重复写 top-level 输出格式（由统一模板提供）。
- **影响文件（示例）**：
  - `prompts/*/static_instructions.md`
  - `prompt_engine.py`
- **最小验收点**：
  - 切换 screen_type 时，prompt 中 `SCENE KNOWLEDGE` 区块内容按 scene 正确变化。

#### V4-T3：STATE_SPEC 按 scene 注入（state_spec）

- **目标**：对齐模板中的 `{{var:state_spec}}`，按当前 screen_type 注入相应 spec（例如 `COMBAT_STATE_SPEC.md`）。
- **实现要点**：
  - 建立 screen_type → spec 文件的映射表（可在 `prompt_engine.py` 内实现）。
  - 缺失文件时应降级为提示文本（而不是 raise）。
- **影响文件（示例）**：
  - `prompt_engine.py`
  - `game_knowledge/communication_mod_protocal/*_STATE_SPEC.md`（若缺失则补齐/确认来源）
- **最小验收点**：
  - COMBAT/MAP/GRID/SHOP_SCREEN 下 prompt 都能看到对应 spec；缺失时不会阻断渲染。

#### V4-T4：Knowledge 分层注入（relevant_knowledge / character_knowledge / combat_knowledge_json）

- **目标**：按模板拆分知识注入，且 **COMBAT 也必须注入 relevant_knowledge**。
- **实现要点**：
  - `relevant_knowledge`：复用 `KnowledgeBase.build_relevant_knowledge(...)`，并扩展到 powers（按模板意图，必要时扩展实体抽取）。
  - `character_knowledge`：从 `KnowledgeBase.query_archetype(character)` 得到结构化 JSON 后渲染为“独立 text block”注入。
  - `combat_knowledge_json`：复用当前 `_build_combat_knowledge_payload` 结构（cards/powers），以 pretty JSON 注入。
- **影响文件（示例）**：
  - `suggestion_generator.py`（knowledge payload 构建策略）
  - `knowledge_base.py` / `state_store.py`（实体抽取与 query API 可能扩展）
  - `prompt_engine.py`（变量注入点与模板变量）
- **最小验收点**：
  - COMBAT prompt 中出现：relevant_knowledge + character_knowledge + combat_knowledge_json（其中 combat_knowledge_json 可直接 `json.loads`）。

#### V4-T5：Memory v0.4（room_history + last_plan）

- **目标**：实现 v0.4 “连贯性闭环”：上一轮 plan 变成下一轮 last_plan；所有 scene 的决策都追加到统一 room_history。
- **实现要点**：
  - 新增 `RoomHistoryBuffer`（或复用/扩展现有 history buffer），元素统一 shape：`{scene, action, reason, plan}`。
  - `last_plan`：在每次 parsed 成功后保存（字符串），下一次 prompt 注入。
  - reset 策略：\n    - room_history 以“同一 room”为边界清空（依赖 state 中 room_type/floor/room_phase 的组合；若无法稳定判定，至少以 floor 变化为强 reset）。\n    - last_plan 至少保证跨轮次生效；是否跨 room 保留可后续再定。
- **影响文件（示例）**：
  - `suggestion_generator.py`
  - `turn_history.py`（可能复用或新增模块）
  - `prompt_engine.py`（注入 `room_history` / `last_plan`）
- **最小验收点**：
  - 连续两轮 LLM 调用：第二轮 prompt 中能看到第一轮 `last_plan`，且 `room_history` 增加一条记录。

#### V4-T5b：Global map_summary memory（跨 scene 复用）

- **目标**：`map_summary` 作为 global memory 缓存下来，并在所有 scene 的 prompt 中注入 `{{var:map_summary}}`，供跨场景决策使用。
- **实现要点**：
  - 在首次计算后持久化保存（与 `deck_summary` 类似作为 global memory）。
  - floor/act 变化时刷新缓存，避免跨楼层使用过期地图信息。
  - 注入内容包含 `floor` 与 `act` 元信息，便于模型校验是否过期。
- **影响文件（示例）**：
  - `suggestion_generator.py`（map_summary 缓存与注入 `runtime["map_summary"]`）
  - `prompt_engine.py`（优先使用 runtime 注入的 map_summary；缺失时才现算）
  - tests（map_summary 跨 scene 持久化与 floor-change 刷新）
- **最小验收点**：
  - 在 MAP scene 计算过一次后，进入非 MAP scene（例如 EVENT）时 prompt 的 `#### Map Summary` 仍能看到同一份缓存。
  - 当 floor 变化后，`map_summary.floor` 更新为新的 floor，并注入新的 summary。

#### V4-T6：v0.4 输出解析与校验（strict）

- **目标**：把解析器从 v0.3 `action_list` 切到 v0.4 `action+reason+plan`，并对 action 做强校验。
- **实现要点**：
  - 新增 `SuggestionResultV04`（建议字段：`action: dict`, `reason: str`, `plan: str`, `errors: list[str]`, `format: str`）。
  - strict top-level keys：必须且仅允许 `action/reason/plan`（默认不允许额外 key，避免漂移）。
  - action object schema 与 `available_commands` 一致性校验（复用 `_validate_action_obj` 思路，但入口变更为单 action）。
- **影响文件（示例）**：
  - `suggestion_generator.py`
  - `llm_client.py`（若有 JSON 提取器/strip 逻辑需调整）
  - tests：`tests/test_suggestion_generator.py` 等
- **最小验收点**：
  - 非 strict 输出会产生 errors 且不会执行；strict 输出能通过校验并执行。

#### V4-T7：单 action 执行与等待策略对齐

- **目标**：执行链路严格执行一个 action，然后等待新 state，再进入下一轮（契合 v0.4 “更频繁状态检查”设计）。
- **实现要点**：
  - 删除/禁用“多动作自动执行”的策略（若仍存在任何 action_list 执行器/auto-run 分支）。
  - WAIT/STATE 的兜底策略要清晰：\n    - 解析失败/校验失败 → 不执行（或仅允许 WAIT）\n    - state 异常（例如 intent=debug）→ 先 STATE 重拉，再决定是否调用 LLM（现有逻辑可复用）
- **影响文件（示例）**：
  - `suggestion_generator.py`（最终 action 到 command 的转换与发送）
  - `transport.py` / `gui_app.py` / `headless_app.py`（若存在执行器逻辑）
- **最小验收点**：
  - 实战运行不会连发 command；每次 action 后都能观察到下一条 `state_received` 事件。

#### V4-T8：Trace schema 升级（含 plan）

- **目标**：trace 的 `instructions_parsed` payload 对齐 v0.4，包含 action/reason/plan，并为回放/调试保留关键信息。
- **实现要点**：
  - `TraceRecorder.record_parsed_result(...)` 的 payload 更新字段：`format`, `action`, `reason`, `plan`, `errors`（必要时加 `last_plan_snapshot`）。
  - `prompt_rendered` 与 `llm_output` 事件保持不变（blob 存储继续沿用）。
- **影响文件（示例）**：
  - `trace_recorder.py`
  - `trace_loader.py` / tests（若 loader 解析 payload）
- **最小验收点**：
  - 跑一段流程后，`events.jsonl` 中能看到每步的 action/reason/plan，且可从 blob 打开 prompt 与原始输出。

#### V4-T9：GUI 展示升级（Prompt/History/Plan）

- **目标**：把 v0.4 新增字段（plan/room_history/last_plan）在 GUI 中可视化，提升迭代效率。
- **实现要点**：
  - LLM history 列表项展示：scene + action.type + reason + plan（可折叠）。
  - Prompt 预览区域显示模板区块（至少能区分 STATIC/SCENE/MEMORY/STATE/SPEC）。
- **影响文件（示例）**：
  - `ui/llm_history_view.py`、`ui/main_window.py`、`gui_app.py`（具体以现有 UI 结构为准）
- **最小验收点**：
  - GUI 能看到最新一条 suggestion 的 action/reason/plan，并能查看上一轮 plan 与 room_history。

#### V4-T10：Prompt 资产与 Patches/Global Knowledge 完整对齐

- **目标**：把 `prompts/**` 的内容对齐模板，减少 fallback 文本与重复规则。
- **实现要点**：
  - `prompts/shared/static_instructions.md` 升级到 v0.4：输出格式改为 action+reason+plan，且补齐 PATCHES KNOWLEDGE 关键条目（potion slot、GRID confirm_up、PROCEED vs SKIP、UUID、available_commands 等）。
  - GLOBAL KNOWLEDGE：按模板 include `game_knowledge/general_advice.md` 与 `game_knowledge/gameplay/*.md`（继续沿用缓存加载策略，但以模板呈现为准）。
- **影响文件（示例）**：
  - `prompts/shared/static_instructions.md`
  - `game_knowledge/general_advice.md` / `game_knowledge/gameplay/*.md`（主要为引用）
- **最小验收点**：
  - prompt 渲染结果与模板结构一致，且无需依赖 `PromptEngine` 的 hardcoded fallback 段落。

#### V4-T11：自动化测试与回归用例更新

- **目标**：为 v0.4 prompt 渲染与解析提供回归保障。
- **实现要点**：
  - 更新/新增单测：\n    - prompt_engine：模板变量替换、state_spec 按 scene 注入\n    - suggestion_generator：strict v0.4 解析、校验失败行为、plan 保存/注入\n    - trace：parsed payload schema 更新后 loader/读取不崩\n  - 测试 prompt 保持小与确定性，避免 token 浪费与 flaky。
- **影响文件（示例）**：
  - `tests/test_prompt_engine.py`
  - `tests/test_suggestion_generator.py`
  - `tests/test_trace_loader.py`
- **最小验收点**：
  - `pytest` 全通过，且至少覆盖一条“v0.4 strict 输出解析成功 + plan 持久化”的用例。

---

## 5. 里程碑交付建议（最小闭环优先级）

建议的最小可运行闭环（用于早期验收与迭代）：
- **闭环 A（核心底座）**：V4-T1 → V4-T3 → V4-T6 → V4-T7  
- **闭环 B（连贯性）**：V4-T5 → V4-T8  
- **闭环 C（可观察性与质量）**：V4-T9 → V4-T10 → V4-T11  

> 注：如果闭环 A 已跑通，则后续 prompt 内容优化（提示词工程）会更高效，因为“错误可见、可定位、可回放”。  

