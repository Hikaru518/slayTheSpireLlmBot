# Iteration v0.3 - 迈向 Act 2：全场景 Prompt 强化 + 可记录可复盘 + 多模型/多 Provider

- **版本号**：v0.3
- **文档完成时间**：2025-12-26

## 0. 背景与范围（Scope / Non-goals）

### 背景

- 本项目目标：使用 LLM 模型游玩 Slay the Spire，并逐步迭代到能够挑战尽可能高难度关卡。
- 本迭代约束：**不修改** `CommunicationMod`（第三方 Mod）代码；仅作为客户端使用其 stdin/stdout 协议与游戏通信。
- v0.2 已实现：LLM 建议生成 + 知识库集成 + 场景化提示词框架（初版）。
- v0.3 起始能力面（v0.2 后已完成，详见**附录 A**）：
  - GUI 支持 `llm auto run` 自动执行闭环（含 10s 超时退出、离开游戏退出、交互锁定）。
  - LLM 调用统一走 OpenAI Python SDK（OpenAI-compatible），支持至少 `deepseek/openai/glm` provider，并提供 GUI “Test & Save” 连通性测试与保存。

### 本迭代范围（Scope）

本迭代的核心是：在已有“LLM 建议 +（可选）auto-run”基础上，**把 LLM 在关键场景的理解能力做扎实，并把全过程记录下来**，以便快速迭代，目标是**稳定推进到 Act 2（并尽可能完成 Act 2）**。

- **全场景 Prompt 强化（重点）**
  - **COMBAT_REWARD（选牌/构筑）**：
    - 让 LLM 具备“**可以跳过**（Skip）”的意识：卡牌不是越多越好。
    - 解释 reward UI 的细节（例如某些奖励“看起来二选一但只展示 relic 名称”等），避免误判。
    - 每次卡组变化后输出并维护一份“**卡组总结/策略摘要**”，并在后续的选牌/升级/战斗中复用。
  - **MAP（路线选择）**：
    - 补齐地图语义：不同地点含义、风险/收益权衡、路线规划思路。
    - 每次选择路线时输出“为什么这么走”的简短总结，并作为后续地图选择的历史上下文。
  - **COMBAT（战斗）**：
    - 补齐 `intent` 词条解释、怪物知识（至少覆盖常见怪物的关键招式/节奏点）。
    - 控制 game_knowledge 注入量：给出“考虑优先级”的 instruction，避免信息过载。
    - 将输出从“单条指令”升级为“**指令列表**”，并定义停止条件：
      - 抽牌发生（牌堆/手牌变化）
      - 怪物数量变化
      - 没有能量了，需要结束回合
      - **END 永远是一个单独的指令**

- **记录与复盘（Logging / Traceability）**
  - 记录一次对局的关键轨迹：每次 state（必要字段或摘要）、提示词输入、选择的模型/provider、LLM 原始输出、解析后的指令列表、实际发送的命令、耗时与错误。
  - 目标是让“为什么这一步这么走”可追溯，并支持快速定位：是状态字段问题、提示词问题、知识注入问题，还是模型问题。

- **Replay（基于 Trace 的对局回放）**
  - 背景：LLM 游玩一局时间较长，用户会“挂着 bot 直到完成”；完成后需要可视化回放来理解每一步决策并进行 debug。
  - 提供一个 replay 页面/能力：可按顺序逐步查看并手动重放本局产生的指令序列，同时能看到对应的 state/prompt/LLM 输出等上下文（全量记录）。

- **稳定性 Bug 修复（协议不变，客户端兜底）**
  - 当发现敌人的 `intent` 为 `debug` / 非法值时，不直接请求 LLM；先自动发起 `STATE` 重拉一次（必要时有限重试），再进入建议生成。

- **体验性提升（Debug/观察能力提升）**
  - GUI 右侧面板新增一个 Tab：查看 **LLM 历史输出**（不止最终 action，还要能看到它“具体打了哪张牌/发了哪些命令”）。

- **不同场景使用不同模型（Multi-model routing）**
  - 支持按场景选择模型：例如“选牌/选路线”用更强的推理模型，“战斗出牌”用更快的模型。
  - 场景至少覆盖：`COMBAT` / `COMBAT_REWARD` / `MAP`（可扩展到 SHOP/EVENT 等）。

- **尝试不同 LLM Provider（性能/成本权衡）**
  - 在现有 DeepSeek/GLM 基础上，新增支持 **Qwen（OpenAI-compatible）**，并保持统一的配置/测试体验。

### 非目标（Non-goals）

- 不承诺 v0.3 就达到“稳定通关/高胜率/高难度爬塔”。
- 不引入强化学习、MCTS、离线大规模评估管线。
- 不修改 `CommunicationMod`，不新增协议字段/命令。
- 不做跨机器/分布式跑局（例如多进程批量刷种子）。

---

## 1. 一句话概括本版本实现的功能

**v0.3 在已有 LLM 建议与 auto-run 基础上，补齐选牌/地图/战斗的提示词与知识注入，输出可执行的指令列表并增强稳定性，同时把对局全过程记录为可复盘的日志轨迹，并支持按场景选择不同模型与更多 provider，以提升推进到 Act 2 的稳定性。**

---

## 2. 用户功能变化（User Stories）

### 功能点列表型 User Stories（本迭代确认范围）

1. **更聪明的选牌（COMBAT_REWARD）**
   用户希望 LLM 在选牌时能结合当前卡组策略做决策，并且在合适时选择 Skip，而不是无脑加牌。

2. **更可靠的路线规划（MAP）**
   用户希望 LLM 能“看懂地图”，能解释不同节点含义，并给出有历史延续性的路线规划理由。

3. **战斗输出指令列表（COMBAT）**
   用户希望 LLM 一次输出一段可执行的指令列表（含 END），并能在抽牌/怪物变化/能量耗尽等情况下自动停止，减少多次往返。

4. **对局可记录、可复盘**
   用户希望每次 LLM 的输入/输出、执行的命令、耗时与错误都能被记录下来，方便定位是“提示词/知识/模型/状态”的哪一环出了问题。

5. **intent=debug 的自动兜底**
   用户希望遇到 `intent` 异常时程序能自动重拉 state 后再决策，避免直接把脏数据喂给 LLM 造成错误建议。

6. **GUI 中查看 LLM 历史输出**
   用户希望在右侧面板中能查看 LLM 的历史输出与实际执行的命令序列，尤其是“具体打了哪张牌”。

7. **按场景切换模型**
   用户希望选牌/地图用更强模型、战斗用更快模型，并能在 GUI 配置中直观设置与测试。

8. **新增 Qwen provider（OpenAI-compatible）**
   用户希望能在不改代码的情况下切换到 Qwen 等 provider，在速度与效果之间做权衡。

9. **Replay：对局回放与逐步 debug**
   用户希望在一局游戏结束后，能在 replay 页面按步骤查看并手动重放 LLM 的指令序列，以观察它每一步做了什么决策、结合当时的 state/prompt/输出进行定位与调试。

---

## 3. 技术/性能上的提升点

- **Prompt 工程体系化**：把 v0.2 的“场景化提示词”扩展到关键场景（至少 COMBAT/COMBAT_REWARD/MAP），并引入“卡组策略摘要”作为跨场景共享记忆。
- **知识注入更可控**：将 intent/怪物知识做成按需注入（而不是一股脑塞进 prompt），并明确“思考优先级”以减少上下文噪声。
- **结构化输出与执行**：从单条 action 升级为“可解析的指令列表”，并实现严格的停止条件与 END 处理规则，提升 auto-run 可靠性。
- **可观测性（Trace）**：把 LLM 输入/输出与执行链路统一记录，支持从日志快速回放“当时看到什么、模型说了什么、我们执行了什么”。
- **模型路由与 provider 扩展**：在 OpenAI-compatible 的统一抽象下，支持按场景选择不同 model，并更容易加入新的 provider（例如 Qwen）。

---

## 4. 这个版本如何推进最终目标（为什么有帮助）

- **把最影响爬塔进度的关键决策做扎实**：选牌与路线决定了卡组成长与资源曲线；战斗策略则决定能否稳定拿到奖励并保血。
- **把“调不动/调不准”的问题变成可诊断**：有了 trace，问题能快速归因到“状态字段异常 / prompt 表达 / 知识注入过载 / 模型性能不足”等具体环节。
- **为更强自动化铺路**：指令列表 + 停止条件 + 多模型路由，是从“单步建议”走向“可靠自动执行”的工程基座。

---

## 5. 验收标准（Definition of Done）

### 5.1 全场景 Prompt 强化（COMBAT/COMBAT_REWARD/MAP）

1. **COMBAT_REWARD**
   - 对选牌提示词增加：可 Skip 的明确指引；卡组不宜膨胀的规则；reward UI 特殊情况说明。
   - 每次卡组变化后，会生成/更新一段“卡组策略摘要”，并在后续选牌/升级/战斗提示词中被引用。

2. **MAP**
   - 提示词包含地图节点语义与路线规划准则（至少能解释：精英/篝火/商店/事件/普通战斗的意义与取舍）。
   - 每次路线选择输出简短“原因总结”，并能在下一次地图选择中作为历史上下文继续使用。

3. **COMBAT**
   - 提示词包含 intent 的词条解释（最少覆盖常见 intent 概念），并能按需注入怪物知识。
   - LLM 输出为“指令列表”，并满足停止规则；`END` 必须是单独命令。

### 5.2 记录与复盘（Trace Logging）

- 每次 LLM 调用至少记录：
  - 场景类型、provider/model、时间戳、耗时
  - prompt（或可复现的 prompt 渲染输入）
  - LLM 原始输出、解析后的指令列表
  - 实际发送的命令序列与对应 state 的关联信息
  - 错误与重试信息（如 intent debug 触发的 STATE 重拉）

### 5.3 intent=debug 兜底

- 当检测到 `intent` 为 `debug` / 非法值时：
  - 不直接调用 LLM
  - 自动发起 `STATE` 重拉（有限次重试）
  - 仅在拿到有效 intent 后才进入建议生成；否则明确报错并停止 auto-run（避免盲打）

### 5.4 GUI：LLM 历史输出 Tab

- GUI 右侧新增 Tab，可查看：
  - 每次建议的原文输出
  - 解析后的指令列表
  - 实际执行的命令（尤其是具体 `PLAY` 了哪张牌）

### 5.5 多模型/多 Provider

- 支持按场景配置 model（至少覆盖 COMBAT / COMBAT_REWARD / MAP），并在 GUI 中可配置与保存。
- 新增 Qwen provider（OpenAI-compatible），并支持 “Test & Save” 连通性测试。

### 5.6 进度目标（Act 2）

- 在 GUI 开启 auto-run 的前提下：
  - 能稳定跑通 Act 1，进入 Act 2；
  - 在至少 1 个固定种子（回归用）上，能推进到 Act 2 中后期（精英/篝火/商店等多节点组合）且无明显卡死；
  - **Act 2 完成口径：击败 Act 2 Boss（进入 Act 3）**；
  - 若未能完成 Act 2，也必须能通过 trace 快速定位导致失败的关键决策点并复盘。

### 5.7 Replay（基于 Trace 的对局回放）

- 基于 trace 日志，提供对局回放能力，至少满足：
  - 能按时间顺序逐步展示本局的关键链路：`state → prompt → LLM 原始输出 → 解析后的指令列表 → 实际执行的命令`
  - 支持用户在 replay 页面“逐步手动重放/查看”指令序列，用于理解决策与 debug
  - 回放数据来源于 trace 的全量记录（而非仅依赖人读日志）

---

## 6. 风险与待决问题（Risks / Open Questions）

### 风险（Risks）

- **Prompt 变长导致上下文挤压**：加入怪物知识/卡组摘要后，可能挤掉关键 state 信息，需要严格控制注入策略与优先级。
- **指令列表的鲁棒解析**：模型输出易漂移，必须有强校验与兜底（否则 auto-run 会更不稳定）。
- **多模型路由带来的行为不一致**：不同模型在同一提示词上可能输出风格不同，需要统一输出约束与解析策略。
- **性能与成本**：选牌/地图若使用推理模型可能更慢；需要可配置并通过日志量化延迟。
- **日志体积与可用性**：全量记录可能很大，需要定义“摘要 vs 全量”的策略（至少先保证可复现与可读）。

### 已确认的决策与约束（Decisions / Constraints）

1. **Act 2 “完成” 的判定口径**：以**击败 Act 2 Boss（进入 Act 3）**为准。
2. **卡组策略摘要的更新频率与格式**：**每次选牌/升级都会更新**；摘要长度控制在**不超过 2k token**（避免挤压关键 state 信息）。
3. **怪物知识覆盖范围**：覆盖 **Act 1/2 全部怪物**的知识（至少包含关键机制/节奏点与高优先级应对）。

### 待决问题（Open Questions）

1. **Qwen 的 OpenAI-compatible endpoint 细节**：暂不在本阶段定死；后续接入时再确认 base_url/model 默认值与兼容差异（例如响应字段/速率限制）。


---

## 附录 A. v0.2 后进行的一次小迭代，已完成的基线能力（Implemented）

> 说明：这部分是 v0.3 目标迭代开始前已经完成的实现回顾，用于明确 v0.3 的“起始能力面”。

### A.1 US-Base-1：一键开启 LLM 自动执行（LLM Auto Run）

- **目标**：在 GUI 中提供一个 `llm auto run` 模式，使 LLM 可以在玩家开启后自动执行 `llm suggestion` 给出的指令，并在每次执行后等待下一次 `state` 再继续。
- **约束**：不修改第三方 `CommunicationMod`（stdin/stdout 协议保持不变）。

#### 验收标准（Acceptance Criteria）

- **默认关闭**：GUI 启动时 `llm auto run` 为 OFF。
- **自动循环**（auto-run ON 时）：
  - 当收到新 `state` 且满足 `in_game == true` 且 `ready_for_command == true` 时，自动触发一次 suggestion 生成。
  - suggestion 生成完成后，自动将建议的 `action` 作为命令发送（等价于手动 “Use Suggestion”）。
  - 发送后等待下一次新的 `state`，然后重复上述流程。
- **退出条件**（auto-run ON 时）：
  - **超时退出**：发送命令后 **10s 内收不到新的 `state`**，auto-run 自动关闭。
  - **离开游戏退出**：任意新 `state` 显示 `in_game == false` 时，auto-run 自动关闭。
- **交互限制**（auto-run ON 时）：
  - 禁用手动 `Use Suggestion` / `Refresh Suggestion`（按钮不可点，热键也不可触发）。
  - 禁用手动发送命令：`Command Input` 输入框与 `Send` 按钮不可用，用户只能查看命令/日志/状态等信息。
  - 用户若要退出该模式，只能关闭 `llm auto run`（或等待自动退出条件触发）。

#### 状态转移图（State Transition Diagram）

```mermaid
stateDiagram-v2
  [*] --> OFF

  OFF --> ON_IDLE: toggle_on
  ON_IDLE --> OFF: toggle_off

  ON_IDLE --> WAITING_SUGGESTION: state_received && in_game && ready_for_command
  WAITING_SUGGESTION --> WAITING_NEXT_STATE: suggestion_done && command_sent
  WAITING_SUGGESTION --> ON_IDLE: suggestion_skipped (trigger not met)

  WAITING_NEXT_STATE --> ON_IDLE: new_state_received
  WAITING_NEXT_STATE --> OFF: timeout_10s

  ON_IDLE --> OFF: state_received && !in_game
  WAITING_SUGGESTION --> OFF: state_received && !in_game
  WAITING_NEXT_STATE --> OFF: state_received && !in_game
```

### A.2 US-Base-2：更容易切换不同 LLM（OpenAI SDK compatible）

作为开发者/玩家，希望能在 GUI 中快速切换不同的 LLM 供应商与模型（例如 DeepSeek / OpenAI / GLM），并且所有调用都统一走 OpenAI SDK compatible 的方式，从而在不改代码的情况下对比不同模型效果与成本。

> Scope：仅支持 OpenAI SDK compatible 的 LLM endpoint（例如 DeepSeek / OpenAI / GLM），非 OpenAI-compatible 的 provider 不在此基线范围内。

#### 验收标准（Acceptance Criteria）

- **统一调用方式**：LLM 请求只通过 OpenAI Python SDK 发起（不手写 HTTP / `requests`）。
- **可切换 Provider**：GUI 的 LLM 配置支持至少 `deepseek/openai/glm` 三种 provider。
- **预设更友好**：
  - 选择 Provider 后自动填充建议的 `Base URL` 与 `Model` 默认值；
  - `Model` 有建议列表，但允许手动输入以支持新模型。
- **统一配置入口**：API key 统一使用 `STS_LLM_API_KEY`（或本地 `llm_config.json`），不依赖 provider-specific 环境变量名。
- **可验证连通性**：支持在 GUI 中通过 “Test & Save” 进行连通性测试并保存配置。

#### 功能规格（Behavior Spec）

- **Timeout 定义**：从“命令发送到 stdout”开始计时，等待 CommunicationMod 推送下一条新 `state`（stdin）到达的最长时间（10s）。
- **并发约束**：
  - 同一时间最多一个 in-flight suggestion（复用 `SuggestionGenerator` 的单 worker 模型）。
  - auto-run 期间不允许用户手动发送/刷新，避免与状态机并发冲突。

#### Tasks（工程任务拆解，已完成）

| Task ID | 任务名称 | 对应 User Story | 主要交付物 | 验收点（简述） |
|---|---|---|---|---|
| T1 | Auto-run 功能端到端（UI + 状态机 + 交互锁定 + 退出条件） | US-Base-1 | `ui/llm_panel.py` `ui/main_window.py` `ui/command_input.py` | auto-run ON 后能自动生成建议并发送；10s 超时/离开游戏自动退出；ON 时禁用手动操作 |
| T2 | LLM 调用统一改为 OpenAI Python SDK（仅 SDK 路径） | US-Base-2 | `llm_client.py` | LLM 请求只走 OpenAI SDK（不手写 HTTP/requests）；错误处理与解析逻辑可用 |
| T3 | LLM 配置标准化（统一 API key 入口 + provider/base_url/model） | US-Base-2 | `config.py` | 通过 `STS_LLM_*` 或 `llm_config.json` 即可切模型/endpoint；不依赖 provider-specific key env |
| T4 | GUI：LLM 配置体验优化（预设默认值 + 可测试保存） | US-Base-2 | `ui/config_dialog.py` | 选择 provider 自动填 base_url/model；Model 有建议列表且可手填；支持 Test & Save |
| T5 | 增加 GLM provider（OpenAI-compatible） | US-Base-2 | `config.py` `ui/config_dialog.py` `llm_client.py` | provider=glm 可用默认 base_url；能通过 Test & Save 验证连通 |

> GLM OpenAI-compatible 参考：[BigModel 模型概览](https://docs.bigmodel.cn/cn/guide/start/model-overview)
