# Iteration v0.3 - Technical Design（迈向 Act 2：全场景 Prompt 强化 + 可记录可复盘 + 多模型/多 Provider）

- **版本号**：v0.3
- **文档状态**：已完成
- **关联目标文档**：`docs/iteration_docs/iteration-v0.3-goals.md`
- **文档时间**：2025-12-26

---

## 目录（Table of Contents）

- [Iteration v0.3 - Technical Design（迈向 Act 2：全场景 Prompt 强化 + 可记录可复盘 + 多模型/多 Provider）](#iteration-v03---technical-design迈向-act-2全场景-prompt-强化--可记录可复盘--多模型多-provider)
  - [目录（Table of Contents）](#目录table-of-contents)
  - [0. 文档信息](#0-文档信息)
    - [0.1 版本号 / 状态 / 关联目标文档](#01-版本号--状态--关联目标文档)
    - [0.2 术语与约定](#02-术语与约定)
  - [1. 概述](#1-概述)
    - [1.1 目标与非目标（Scope / Non-goals）](#11-目标与非目标scope--non-goals)
    - [1.2 关键约束与假设](#12-关键约束与假设)
    - [1.3 v0.2 基线能力回顾](#13-v02-基线能力回顾)
  - [2. 技术选型（Tech Stack \& Rationale）](#2-技术选型tech-stack--rationale)
    - [2.1 Prompt 组织形态与模板策略](#21-prompt-组织形态与模板策略)
    - [2.2 Trace/Logging：落盘格式与可复现性](#22-tracelogging落盘格式与可复现性)
      - [2.2.1 Replay（基于 Trace 的对局回放）](#221-replay基于-trace-的对局回放)
    - [2.3 多模型/多 Provider：OpenAI-compatible 抽象延续与扩展（Qwen）](#23-多模型多-provideropenai-compatible-抽象延续与扩展qwen)
  - [3. 系统设计（Architecture）](#3-系统设计architecture)
    - [3.1 v0.3 新增/调整的模块划分（相对 v0.2）](#31-v03-新增调整的模块划分相对-v02)
      - [3.1.1 Trace 记录组件](#311-trace-记录组件)
      - [3.1.2 Scene Router（按场景选 model/provider）](#312-scene-router按场景选-modelprovider)
      - [3.1.3 Prompt 资产组织（prompts/ + shared）](#313-prompt-资产组织prompts--shared)
      - [3.1.4 Deck Strategy Summary（跨场景共享“卡组策略摘要”）](#314-deck-strategy-summary跨场景共享卡组策略摘要)
      - [3.1.5 LLM 输出解析与指令列表执行约束](#315-llm-输出解析与指令列表执行约束)
      - [3.1.6 Replay 子系统（trace 读取与回放驱动）](#316-replay-子系统trace-读取与回放驱动)
    - [3.2 关键数据流与时序](#32-关键数据流与时序)
      - [3.2.1 状态接收 → 场景识别 → prompt 渲染 → LLM 调用 → 解析 → UI 展示](#321-状态接收--场景识别--prompt-渲染--llm-调用--解析--ui-展示)
      - [3.2.2 auto-run：指令列表执行循环与停止条件](#322-auto-run指令列表执行循环与停止条件)
      - [3.2.3 Trace：一次调用的记录链路](#323-trace一次调用的记录链路)
      - [3.2.4 Replay：trace → 回放展示/逐步重放](#324-replaytrace--回放展示逐步重放)
    - [3.3 核心数据结构设计](#33-核心数据结构设计)
      - [3.3.1 TraceEvent / TraceSession（run\_id、step\_id、scene、provider/model、timing、payload）](#331-traceevent--tracesessionrun_idstep_idsceneprovidermodeltimingpayload)
      - [3.3.2 SceneType 与路由配置结构](#332-scenetype-与路由配置结构)
      - [3.3.3 InstructionList（commands + stop\_reason + validation errors）](#333-instructionlistcommands--stop_reason--validation-errors)
      - [3.3.4 DeckSummary（触发点、长度上限、注入策略）](#334-decksummary触发点长度上限注入策略)
    - [3.4 Prompt 设计（按场景）](#34-prompt-设计按场景)
      - [3.4.1 COMBAT](#341-combat)
      - [3.4.2 COMBAT\_REWARD](#342-combat_reward)
      - [3.4.3 MAP](#343-map)
      - [3.4.4 shared（静态规则/命令规范/输出格式）](#344-shared静态规则命令规范输出格式)
    - [3.5 稳定性与兜底](#35-稳定性与兜底)
      - [3.5.1 intent=debug/非法：STATE 重拉策略](#351-intentdebug非法state-重拉策略)
      - [3.5.2 解析失败/漂移：强校验、容错、降级策略（不盲打）](#352-解析失败漂移强校验容错降级策略不盲打)
  - [4. UI 设计（v0.3 变更点）](#4-ui-设计v03-变更点)
    - [4.1 右侧新增 Tab：LLM 历史输出](#41-右侧新增-tabllm-历史输出)
    - [4.2 配置入口：按场景配置 model/provider 的 UI 方案](#42-配置入口按场景配置-modelprovider-的-ui-方案)
    - [4.3 Replay 页面（逐步回放与 debug）](#43-replay-页面逐步回放与-debug)
  - [5. 配置与兼容性](#5-配置与兼容性)
    - [5.1 llm\_config.json 扩展：scene → provider/model 映射](#51-llm_configjson-扩展scene--providermodel-映射)
    - [5.2 Qwen provider 接入约定（OpenAI-compatible）](#52-qwen-provider-接入约定openai-compatible)
    - [5.3 配置破坏性变更与迁移说明](#53-配置破坏性变更与迁移说明)
  - [6. 任务拆解（Milestones / Task Breakdown）](#6-任务拆解milestones--task-breakdown)
    - [6.1 拆解原则](#61-拆解原则)
    - [6.2 任务概览表（按顺序）](#62-任务概览表按顺序)
    - [6.3 逐任务详细说明](#63-逐任务详细说明)
        - [T1：TraceRecorder 落盘底座](#t1tracerecorder-落盘底座)
        - [T2：Scene Router + RoutingConfig](#t2scene-router--routingconfig)
        - [T3：Prompt 资产补齐（COMBAT/COMBAT\_REWARD/MAP）](#t3prompt-资产补齐combatcombat_rewardmap)
        - [T4：InstructionList 解析与校验](#t4instructionlist-解析与校验)
        - [T5：指令列表执行器（auto-run）](#t5指令列表执行器auto-run)
        - [T6：intent=debug/非法兜底](#t6intentdebug非法兜底)
        - [T7：GUI：LLM History Tab（parsed-only）](#t7guillm-history-tabparsed-only)
        - [T8：GUI：Routing 配置页](#t8guirouting-配置页)
        - [T9：Qwen provider 接入](#t9qwen-provider-接入)
        - [T10：Replay Tab + 回放控制器](#t10replay-tab--回放控制器)
  - [7. 验收与测试计划（对齐 v0.3 DoD）](#7-验收与测试计划对齐-v03-dod)
    - [7.1 Prompt 强化三场景验收用例](#71-prompt-强化三场景验收用例)
      - [7.1.1 COMBAT\_REWARD（选牌/跳过）](#711-combat_reward选牌跳过)
      - [7.1.2 MAP（路线选择）](#712-map路线选择)
      - [7.1.3 COMBAT（战斗，指令列表）](#713-combat战斗指令列表)
    - [7.2 Trace 完整性检查清单（最小必记字段）](#72-trace-完整性检查清单最小必记字段)
      - [7.2.1 目录结构（每局一个目录）](#721-目录结构每局一个目录)
      - [7.2.2 事件序列（最小闭环）](#722-事件序列最小闭环)
      - [7.2.3 TraceEvent 必记字段（最小）](#723-traceevent-必记字段最小)
      - [7.2.4 一致性检查（人工/脚本均可）](#724-一致性检查人工脚本均可)
    - [7.3 intent=debug 兜底回归用例](#73-intentdebug-兜底回归用例)
    - [7.4 GUI：LLM History Tab 手测清单](#74-guillm-history-tab-手测清单)
    - [7.5 多模型路由与 Qwen 连通性测试](#75-多模型路由与-qwen-连通性测试)
      - [7.5.1 路由生效（scene → provider/model/base\_url）](#751-路由生效scene--providermodelbase_url)
      - [7.5.2 Qwen provider Test \& Save](#752-qwen-provider-test--save)
    - [7.6 Replay 回放验收与手测清单](#76-replay-回放验收与手测清单)
      - [7.6.1 trace 加载与索引](#761-trace-加载与索引)
      - [7.6.2 安全护栏（ready/in\_game gating）](#762-安全护栏readyin_game-gating)
      - [7.6.3 逐步执行（默认等待策略）](#763-逐步执行默认等待策略)
      - [7.6.4 超时与恢复](#764-超时与恢复)
      - [7.6.5 Pause/接管](#765-pause接管)
    - [7.7 任务—验收映射（Task → DoD）](#77-任务验收映射task--dod)
  - [8. 风险与开放问题（Risks / Open Questions）](#8-风险与开放问题risks--open-questions)
    - [8.1 prompt 变长导致上下文挤压](#81-prompt-变长导致上下文挤压)
    - [8.2 指令列表解析鲁棒性](#82-指令列表解析鲁棒性)
    - [8.3 多模型行为不一致](#83-多模型行为不一致)
    - [8.4 Qwen endpoint 细节待确认](#84-qwen-endpoint-细节待确认)
  - [附录](#附录)
    - [附录 A. Trace 文件示例（目录结构 / JSONL 示例）](#附录-a-trace-文件示例目录结构--jsonl-示例)
    - [附录 B. 指令列表输出规范示例](#附录-b-指令列表输出规范示例)
    - [附录 C. 场景字段映射表（state → scene 判定依据）](#附录-c-场景字段映射表state--scene-判定依据)

---

## 0. 文档信息

本设计文档面向代码实现，目标是把 `iteration-v0.3-goals.md` 中的需求拆解为可落地的模块、数据结构、数据流与验收方案。

### 0.1 版本号 / 状态 / 关联目标文档

- **版本号**：v0.3
- **文档状态**：草案（Draft）
- **关联目标文档**：`docs/iteration_docs/iteration-v0.3-goals.md`

### 0.2 术语与约定

- **语言与风格**：中文为主；少量工程术语保留英文（例如 Trace/Scene/Instruction List）。
- **Scene（场景）**：由 `screen_type` 与状态字段判定的当前决策场景。本迭代至少覆盖：
  - `COMBAT`：战斗出牌与结束回合
  - `COMBAT_REWARD`：战斗奖励选牌/跳过
  - `MAP`：地图路线选择
  - 说明：`SHOP` / `EVENT` 等场景在架构上允许扩展，但 v0.3 不作为强验收范围（见 1.1）。
- **Instruction List（指令列表）**：LLM 一次输出的一段“可执行命令列表”，用于减少多次往返；并遵守停止规则：
  - 抽牌发生（牌堆/手牌变化）
  - 怪物数量变化
  - 没有能量了，需要结束回合
  - **`END` 永远是一个单独的指令**
- **Trace（可追溯记录）**：对局过程中可复盘的记录链路，用于回答“当时状态是什么、prompt 是什么、模型输出了什么、我们解析成什么、实际执行了什么、耗时与错误如何”。
- **Provider / Model**：OpenAI-compatible 生态下的 LLM 服务提供方（provider）与模型名（model）。
- **Routing（路由）**：按场景（Scene）选择不同 provider/model 的策略与配置。

---

## 1. 概述

v0.3 的核心目标是：在 v0.2 的“LLM 建议 +（可选）auto-run”基础上，把关键场景（选牌/地图/战斗）的理解与输出约束做扎实，并把全过程记录为可复盘的 trace，支持快速定位问题与迭代。

### 1.1 目标与非目标（Scope / Non-goals）

**目标（v0.3）**

- **全场景 Prompt 强化（重点）**：覆盖 `COMBAT` / `COMBAT_REWARD` / `MAP`，并引入“卡组策略摘要（Deck Strategy Summary）”作为跨场景共享上下文。
- **结构化输出与执行（COMBAT）**：从单条 action 升级为 **指令列表（Instruction List）**，并定义停止条件与 `END` 的强约束（见 0.2）。
- **Trace Logging（可记录、可复盘）**：记录每次 LLM 调用的输入/输出/解析/执行链路与耗时、错误、重试信息，支持快速归因（状态字段 / prompt / 知识注入 / 模型）。
- **稳定性兜底（intent=debug/非法）**：当发现敌人 `intent` 为 `debug` 或非法值时，不直接请求 LLM；先自动发起 `STATE` 重拉（有限重试），再进入决策；若仍无效则停止 auto-run，避免盲打。
- **GUI 可观察性提升**：GUI 右侧新增 Tab：查看 **LLM 历史输出（parsed result）**，用于快速复盘与 debug（v0.3 先做最小展示，不在该 Tab 中对照 raw/executed）。
- **多模型路由（Multi-model routing）**：支持按场景配置 model/provider（至少覆盖 `COMBAT` / `COMBAT_REWARD` / `MAP`）。
- **新增 Qwen provider（OpenAI-compatible）**：在统一抽象与配置体验下新增 Qwen，并保持 “Test & Save” 连通性测试体验一致。

**可扩展但非强验收范围（v0.3）**

- **`SHOP` / `EVENT` 等其他场景**：架构与配置允许扩展到更多场景，但 v0.3 的主要验收聚焦 `COMBAT` / `COMBAT_REWARD` / `MAP`。

**非目标（Non-goals）**

- 不承诺 v0.3 达到“稳定通关/高胜率/高难度爬塔”。
- 不引入强化学习、MCTS、离线大规模评估管线。
- 不修改 `CommunicationMod`，不新增协议字段/命令。
- 不做跨机器/分布式跑局（例如多进程批量刷种子）。

### 1.2 关键约束与假设

**强约束（必须遵守）**

- **不修改 `CommunicationMod`**：仅作为客户端使用其 stdin/stdout 协议。
- **stdout/stderr 协议隔离**：
  - stdout **只允许输出协议内容**（仅 `ready` 与“命令文本”两类输出）。
  - 任何日志/调试信息必须走 stderr/文件/GUI，避免协议污染。
- **LLM 调用路径强约束**：所有 LLM 调用统一使用 **OpenAI Python SDK（OpenAI-compatible）**，不引入 provider-specific 的 HTTP 手写路径。

**环境假设**

- 运行环境：Windows；Python 进程由 Windows 端 `CommunicationMod` 启动。
- Python 版本：3.10+。
- Provider 范围：v0.2 基线支持 `deepseek/openai/glm`；v0.3 在此基础上新增 `qwen`（OpenAI-compatible）。

### 1.3 v0.2 基线能力回顾

v0.3 的设计建立在 v0.2 已具备的基线能力之上（仅列出与 v0.3 直接相关的部分）：

- **GUI 支持 `llm auto run` 自动执行闭环**：含 10s 超时退出、离开游戏退出、交互锁定（auto-run 期间禁用手动刷新/发送等交互）。
- **LLM 调用已统一走 OpenAI Python SDK（OpenAI-compatible）**：并已支持至少 `deepseek/openai/glm` provider；GUI 提供 “Test & Save” 连通性测试与保存。
- **场景化提示词框架（初版）已存在**：v0.3 将在此基础上补齐并强化关键场景（至少 `COMBAT` / `COMBAT_REWARD` / `MAP`），并引入跨场景共享记忆（卡组策略摘要）与更强的输出约束。
- **避免并发 in-flight（单并发建议生成）**：同一时刻最多允许一个“建议生成/LLM 调用”处于进行中（in-flight），以避免输出与执行链路交错，降低 auto-run 与 trace 关联的时序复杂度。

---

## 2. 技术选型（Tech Stack & Rationale）

本章描述 v0.3 的关键技术选型与取舍，重点解释为什么这样做能更好地满足：
- 全场景 prompt 强化（且便于快速迭代）
- 全链路可复盘（traceability）
- 多模型/多 provider 扩展（保持统一抽象与配置体验）

### 2.1 Prompt 组织形态与模板策略

**选型结论：采用“文件化 prompt 模板 + 轻量 include/var 机制 + KV-cache 友好拼接”的方案**，并延续 v0.2 已实现的 `prompts/` 目录结构。

- **模板存储位置**：运行时 prompt 模板放在仓库根目录 `prompts/` 下（与设计文档 `docs/` 分离）。
  - 现状（v0.2 基线）：`prompts/shared/static_instructions.md`、`prompts/combat/static_instructions.md`、`prompts/combat/history_command.md`。
  - v0.3 规划：在不引入复杂模板引擎依赖的前提下，按场景补齐对应的静态模板（例如 `MAP` / `COMBAT_REWARD`），并在 shared 中复用共通规则。
- **模板机制**：使用 `PromptTemplateLoader` 的轻量能力：
  - `{{include: relative/path.md}}`：以“文件包含”的方式组合 prompt 片段，便于复用与分层维护。
  - `{{var:name}}`：用于在渲染阶段注入少量变量（例如把本地的 gameplay reference block 注入到静态模板中）。
- **KV-cache 友好**：静态指令（规则/输出格式/常识性参考）置于 prompt 前部；动态上下文（state/知识注入/历史）置于后部，以提升重复调用场景下的缓存命中概率并降低成本/延迟（不同 provider 是否真正启用 KV cache 不做强假设，但结构上保持友好）。
- **鲁棒与可控**：
  - **模板缺失兜底**：当模板文件缺失/读取失败时，允许回退到代码内置的默认指令块，避免运行时崩溃（用于开发期/用户误删文件时的容错）。
  - **长度护栏**：保留 `STS_PROMPT_MAX_TOKENS` 的近似 token 上限检查（保守估计），用于防止 prompt 失控挤压关键 state 字段。
- **v0.3 特别约束（与 goals 对齐）**：
  - 对 `COMBAT`：prompt 要求输出 **指令列表**（而非单条 action），并明确停止条件与 `END` 单独命令规则。
  - 对 `COMBAT_REWARD`：prompt 必须强调 **可 Skip** 的意识，并引入“卡组策略摘要”作为跨场景共享上下文（具体摘要格式与注入策略在第 3 章展开）。

### 2.2 Trace/Logging：落盘格式与可复现性

**选型结论：新增结构化 Trace（JSONL + 分文件大对象），与现有文本日志并行存在。**

- **为什么不只靠文本日志**：
  - v0.3 的目标不仅是“看见日志”，而是能稳定回答“这一回合为什么这么走/是不是 prompt 或 state 或模型导致的”，需要结构化字段把一次调用的输入/输出/执行链路严格关联起来。
- **Replay（v0.3 feature）驱动的全量记录**
  - 背景：LLM 游玩一局时间较长，用户会“挂着 bot 直到完成”；因此需要一个 replay 页面来逐步手动重放指令，观察决策过程并进行 debug。
  - 结论：既然要做 replay，我们选择 **B：全量记录**。Trace 需要可按时间顺序重建并回放整局链路：
    - `state → prompt → LLM raw output → parsed instruction list → executed commands`
  - 含义：Trace 不是“可选调试信息”，而是 replay 的数据源与事实依据；因此必须保证事件顺序、关联字段、以及大对象引用（path）的稳定可读。
- **落盘格式选择：JSONL（逐行 JSON）**
  - **追加写入友好**：trace 在对局过程中持续产生，JSONL 便于 append，且在进程异常退出时也更不容易整体损坏。
  - **易检索/可脚本化**：后续可以用简单脚本按 `run_id/scene/step_id` 过滤、聚合耗时、回放某一步的输入输出。
- **大对象（prompt / raw output / state）分文件存储**
  - 原因：这些字段体积可能很大，直接塞进 JSONL 会导致单行过长、diff 与查看不友好、也不利于 UI 打开速度。
  - 方案：JSONL 事件里存 `path` 引用（例如 `prompt_path` / `state_path` / `llm_raw_path`），并保持“可复现”所需的最小元数据（scene/provider/model/timing 等）。
- **与现有日志系统关系**
  - 继续保留 `logging` 的 stderr/文件/GUI Logs 面板作为“面向人”的运行日志。
  - Trace 作为“面向复盘/工具”的结构化记录，两者互补：日志用于实时排障，trace 用于事后复盘与回放。
- **记录粒度（v0.3 最小闭环）**
  - 至少覆盖：场景类型、provider/model、时间戳/耗时、prompt（或可复现输入）、LLM 原始输出、解析后的指令列表、实际发送命令、错误与重试信息。
  - 说明：具体的事件类型与字段结构（TraceEvent/TraceSession）在第 3 章的数据结构部分给出规范。

#### 2.2.1 Replay（基于 Trace 的对局回放）

本节定义 v0.3 的 Replay 能力：在一局对局结束后，用户可以基于 trace **连接 CommunicationMod**，按顺序手动执行当时的命令，并逐步查看/对照 LLM 的决策链路，用于理解与 debug。

**背景**

- 由于 LLM 游玩一局时间较长，用户往往需要“挂着 bot 直到完成”；因此 debug 的主要场景从“实时盯住”转为“事后复盘”。
- 现有仓库已经有 `run_gui_replay.py`（离线把一组 state JSON 喂进 GUI），v0.3 的 replay 将在理念上延续“离线回放”，但数据源改为 **trace**，并把 LLM 相关链路（prompt / 输出 / 解析 / 执行命令）同步展示。

**v0.3 范围与安全策略（重要）**

- **连接 CommunicationMod 的“可控回放执行器”**：Replay 会在连接到 CommunicationMod 的前提下工作，允许用户按顺序**手动触发发送** trace 中记录的命令（stdout 仍然只输出命令文本）。
- Replay 的“手动重放”含义是：用户在 UI 中逐步推进到下一步（next），并在每一步**显式确认**后发送该步命令，观察该步的 **输入（state/prompt）与输出（LLM raw / parsed / executed）**，以及游戏返回的新 `state`。
- **安全护栏（最小要求）**：
  - 仅当 `ready_for_command == true` 且 `in_game == true` 时允许发送下一条命令。
  - UI 必须明确展示“将要发送的命令文本”，并提供手动确认（例如按钮/快捷键）。
  - 任何异常（缺失 state、命令不在 trace、命令发送失败、长时间收不到新 state）都应中止回放并提示，而不是自动连发。

**用户工作流（最小闭环）**

- 用户运行/完成一次对局（bot 可能长时间运行）。
- 对局结束后，用户打开 replay（入口可为 GUI 内页面或独立 replay runner；具体 UI 位置在第 4 章定义）。
- 用户在 replay 页面按步骤查看：
  - 当时的 `state`（最好能切换“原始 JSON”与“关键字段摘要”）
  - 当时渲染出的 `prompt`
  - LLM 的 `raw output`（含 reasoning/content，如果有）
  - 解析后的 `instruction list`
  - 实际执行的 `commands`（尤其 `PLAY` 的索引/牌名等）

**最小交互（MVP）**

- **Step 导航**：`Prev / Next`，以及按 `step_id` 跳转。
- **链路对齐展示**：同一个 step 下，展示一组强关联对象：
  - `state`（before）
  - `prompt`
  - `llm_output_raw`
  - `parsed_instructions`
  - `executed_commands`
  - （可选）执行后的 `state`（after），若 trace 里能关联到下一条 state
- **复制/导出**：至少支持复制 prompt 与命令文本（方便手动复现与提 bug）。

**对 Trace 的数据契约（Replay 反向约束）**

为保证 replay 可用，trace 必须满足以下约束（事件类型与字段在第 3 章详细定义；此处是 replay 的“必要条件”）：

- **强关联键**
  - 必须存在 `run_id`（一次对局/一次回放会话的全局标识）
  - 必须存在单调递增的 `step_id`（用于 UI 顺序与跳转）
  - 必须存在 `scene`（用于按场景分组/过滤与后续多模型路由复盘）
- **事件顺序**
  - replay 需要能按时间顺序重建：`state → prompt → llm_output → parsed_instructions → executed_commands`
  - 允许某些步骤缺失部分事件（例如 LLM 调用失败），但必须明确记录错误，并让 UI 能展示“该步缺了什么/为什么缺”。
- **大对象可读性**
  - `state/prompt/raw_output` 建议落盘为独立文件，并在 JSONL 事件中提供 `*_path` 引用。
  - 路径必须是相对 trace 根目录的稳定路径，便于移动/打包/分享。
- **命令可追踪**
  - `executed_commands` 必须以“发送到游戏的原始命令行”为准记录（source of truth）。
  - 若能额外记录结构化字段（例如 `PLAY` 对应的卡牌名/uuid/hand snapshot），可显著提升 debug 效率，但不作为 v0.3 的硬要求（可在第 3/4 章作为增强项）。

**与现有 `run_gui_replay.py` 的关系**

- `run_gui_replay.py` 已验证“离线把 state 序列喂给 GUI”是可行的。
- v0.3 的 replay 将引入“从 trace 读取 state 序列 + 同步显示 LLM 链路”的能力：相比 `run_gui_replay.py`，多了 step 概念与 trace 关联对象展示（prompt/output/commands）。

### 2.3 多模型/多 Provider：OpenAI-compatible 抽象延续与扩展（Qwen）

**选型结论：继续坚持“所有 provider 都走 OpenAI Python SDK（OpenAI-compatible）”，通过 `base_url + model` 实现扩展；Qwen 以 OpenAI-compatible endpoint 的形式接入。**

- **统一调用栈（强约束）**
  - v0.3 明确要求所有 LLM 调用统一使用 OpenAI Python SDK，不引入 provider-specific SDK/HTTP 手写路径，避免出现多套请求/错误处理/流式解析逻辑导致维护成本上升。
- **Provider 扩展方式**
  - `deepseek/openai/glm` 已通过 OpenAI SDK 的 `base_url` 机制接入并复用同一套调用逻辑。
  - v0.3 新增 `qwen` 时，原则上同样只需要：
    - 配置默认 `base_url`
    - 配置默认 `model`（并允许用户自定义）
    - 复用现有 `OpenAIClient`（含 stream 与错误分类处理）
- **多模型路由（Multi-model routing）**
  - 选牌/地图/战斗的“速度 vs 推理能力”诉求不同，因此选型上必须支持按 Scene 路由不同的 model/provider。
  - 路由属于“配置驱动”，默认保持简单：按 `scene -> (provider, model)` 映射；具体配置结构在第 5 章展开。

**参考链接**

- [OpenAI Python SDK（openai-python）](https://github.com/openai/openai-python)
- [Qwen（官方开源仓库；OpenAI-compatible endpoint 细节在 v0.3 作为待确认项）](https://github.com/QwenLM/Qwen)

---

## 3. 系统设计（Architecture）

本章给出 v0.3 的整体架构设计：在不修改 `CommunicationMod` 的前提下，补齐“全场景 prompt + 指令列表 + trace + replay + 多模型路由”的端到端链路，并确保 stdout 协议安全（只输出 `ready` 与命令文本）。

### 3.1 v0.3 新增/调整的模块划分（相对 v0.2）

v0.3 在现有模块基础上新增/强化以下能力模块（均在 Python 客户端侧实现，不改协议）：

- **TraceRecorder（新增）**：将 state/prompt/LLM 输出/解析结果/实际发送命令统一记录为结构化 trace，作为 replay 的事实数据源。
- **SceneRouter（新增）**：按 scene 选择不同 provider/model（配置驱动），并与 trace 记录对齐。
- **DeckSummaryManager（新增）**：维护“卡组策略摘要”，在选牌/升级后更新，并在后续场景 prompt 中注入。
- **InstructionListParser + CommandExecutor（新增）**：解析 LLM 输出为指令列表，并在 COMBAT 场景按停止条件安全执行（保持单 in-flight）。
- **ReplayController（新增）**：加载 trace 并连接 CommunicationMod，允许用户逐步手动执行 trace 中的命令序列，同时展示链路对照信息。

#### 3.1.1 Trace 记录组件

**目标**：让每一步行为可追溯、可复盘、可用于 replay 回放。

**关键约束**

- stdout 仍然只允许输出命令文本（trace 落盘必须走文件/GUI/内存，不得污染 stdout）。
- step 粒度：**`step_id` 以“实际发送到 stdout 的每一条命令”为单位递增**（你已确认）。
- 需要支持从任意 step 跳转（因此 trace 必须可索引/可快速定位）。

**落盘结构（每局一个目录）**

- `trace_runs/<timestamp>-<run_id>/`
  - `events.jsonl`：结构化事件流（逐行 JSON）
  - `blobs/`：大对象文件（state/prompt/raw output 等），由事件通过 `*_path` 引用
  - （可选）`index.json`：step 索引（便于快速跳转；v0.3 可先在加载时扫描生成内存索引）

**事件模型（概念）**

- `state_received`：收到 state（用于关联“执行前 state”与“执行后 state”）
- `prompt_rendered`：渲染完成的 prompt（对应一次 LLM 调用的输入）
- `llm_output`：LLM raw 输出（reasoning/content）
- `instructions_parsed`：解析后的指令列表（含校验错误/stop rule）
- `command_sent`：实际发送到 stdout 的命令（本迭代 step_id 的事实依据）
- `error` / `retry`：错误与重试（例如 intent=debug 触发的 STATE 重拉）

说明：具体字段在 3.3 定义；此处强调事件类型与顺序约束（见 3.2 与 2.2.1）。

#### 3.1.2 Scene Router（按场景选 model/provider）

**目标**：按场景选择“更强/更快/更便宜”的模型，同时保持统一调用栈（OpenAI SDK）与统一 trace 记录字段。

**设计选择（你已确认）**

- 路由逻辑放在 **SuggestionGenerator（或其上层）**，而不是塞进 LLMClient 内部。
- 路由配置为 `scene -> (provider, model)` 映射，默认简单可解释。

**执行点**

- 在生成 prompt 前，先确定 scene：
  - 现有逻辑：`SuggestionGenerator._infer_scene_type(game_state)`（处理 `screen_type=NONE` 但 `room_phase=COMBAT` 的特殊情况）
- 选中 scene 后，从配置读出目标 `(provider, model, base_url, temperature, max_tokens, timeout...)`，构造/复用对应的 `LLMClient` 实例（仍保证单 in-flight）。
- trace 事件必须记录最终选中的 `scene/provider/model/base_url` 与耗时，用于复盘对比。

#### 3.1.3 Prompt 资产组织（prompts/ + shared）

**目标**：prompt 能快速迭代、可复用、可控长度，并能在 trace/replay 中完整重现。

**现状与延续**

- v0.2 已实现 `prompts/` 文件化模板 + include/var，且 `PromptEngine` 在启动时加载并缓存展开内容。

**v0.3 扩展点**

- 在 `prompts/` 下补齐/扩展关键场景模板：
  - `combat/`：升级为指令列表输出规范 + 停止条件（END 单独命令等）
  - `map/`：路线规划准则 + 原因总结输出
  - `combat_reward/`：明确可 Skip + reward UI 易错点 + DeckSummary 注入
  - `shared/`：共通规则（命令规范、输出格式、思考优先级）

**可复现性要求**

- trace 中必须能重现“当时送给 LLM 的完整 prompt”，因此 `prompt_rendered` 事件必须记录：
  - 完整 prompt 内容（建议 blob 文件）或可确定性重渲染所需的模板版本标识 + 变量值（v0.3 先记录完整 prompt 为主）。

#### 3.1.4 Deck Strategy Summary（跨场景共享“卡组策略摘要”）

**目标**：在选牌/升级/构筑场景中维护一个“卡组策略摘要”，并在后续决策中复用，提升跨场景一致性。

**生命周期（你已确认）**

- v0.3 先 **仅内存保存**（进程结束即丢失）。
- 但每次更新后的摘要需要写入 trace（用于 replay/复盘）。

**更新触发点（建议）**

- `COMBAT_REWARD`：选牌或 Skip 后更新
- `REST`：升级/移除等导致卡组变化后更新（若 v0.3 先不覆盖该场景，则保留为扩展点）

**注入策略（原则）**

- 摘要长度受控（goals 要求不超过约 2k token 的量级）。
- 注入位置：放在各场景动态上下文中，且放在 state 之后/或紧邻决策相关信息，避免挤压关键 state 字段（具体 placement 在 3.4 展开）。

#### 3.1.5 LLM 输出解析与指令列表执行约束

**目标**：将模型输出从“单条 action”升级为“可解析的指令列表”，并在 auto-run 与 replay 中安全执行。

**核心原则**

- **单 in-flight**：同一时刻最多一个建议生成在进行（现状 `ThreadPoolExecutor(max_workers=1)`，并在新请求到来时取消旧 future）。
- **严格校验**：解析失败时不盲打；必要时退化为 `WAIT` 并要求人工介入。
- **STOP 条件清晰**：尤其在 COMBAT，必须按抽牌/怪物变化/能量耗尽/END 规则停止。

**执行模型（概念）**

- `InstructionListParser`：将 LLM 输出解析为 `InstructionList {commands[], stop_reason, errors[]}`
  - 校验命令合法性（动词在 `available_commands` 中；参数格式符合约定）
  - 强制 `END` 单独一条命令（若模型把 END 拼在一行或夹杂解释，视为解析错误或自动修复）
- `CommandExecutor`：在 auto-run 模式下逐条发送命令，并在每条命令后等待新 state（或至少等待 state 发生关键变化），满足停止条件才继续/停止

说明：现有 v0.2 auto-run 只会发送单条 action；v0.3 将把这一层升级为“指令列表执行器”，以减少往返。

#### 3.1.6 Replay 子系统（trace 读取与回放驱动）

**目标**：基于 trace，连接 CommunicationMod，允许用户按顺序逐步手动执行当时的命令序列，并对照展示当时链路信息（state/prompt/LLM 输出/解析/执行）。

**关键设计点（与你确认一致）**

- step 粒度：**每条实际发送命令 = 一个 step_id**
- 允许从任意 step 跳转开始 replay
- 发送每条命令后：**必须等待下一条 state** 才能继续下一步（默认策略）
- 用户可随时停止 replay，并改为手动输入/执行 LLM 建议（接管控制权）

**建议的状态机（UI/控制层）**

- `IDLE`：未加载 trace
- `LOADED`：已加载 trace + 索引
- `RUNNING_WAIT_READY`：等待 `ready_for_command`
- `RUNNING_WAIT_USER_CONFIRM`：等待用户确认发送下一条命令
- `RUNNING_WAIT_NEXT_STATE`：命令已发送，等待新 state（带超时）
- `PAUSED`：用户暂停（此时允许手动 Command Input）
- `STOPPED/ERROR`：错误或用户停止

### 3.2 关键数据流与时序

本节描述三条关键链路：实时建议生成、auto-run 指令列表执行、以及 replay 回放执行。

#### 3.2.1 状态接收 → 场景识别 → prompt 渲染 → LLM 调用 → 解析 → UI 展示

**实时建议生成（v0.2 基线 + v0.3 扩展）**

1. **状态接收**：`StdinReaderThread` 从 stdin 读取 JSON 行，解析为 dict，放入 `state_queue`（清空旧数据，只保留最新）。
2. **主线程消费状态**：`gui_app.poll_state_queue()` 取最新 state，更新：
   - `state_store.update_state(latest)`
   - UI：State JSON、分类字段、状态栏
3. **场景识别**：`SuggestionGenerator._infer_scene_type(game_state)` 得到 scene。
4. **prompt 渲染**：`PromptEngine.render(scene_type, state, knowledge, runtime)` 生成完整 prompt，并在 UI 中展示（便于 debug）。
5. **LLM 调用（单 in-flight）**：`SuggestionGenerator.request_suggestion()` 提交后台任务；期间如果新 state 到达，可取消旧任务。
6. **输出解析（v0.3 分两层）**：
   - 先保留 raw 输出（reasoning/content）
   - 解析为结构化结果（v0.2 是 action/reason；v0.3 对 COMBAT 变为 InstructionList）
7. **UI 展示**：
   - LLM Panel 显示 action/或指令列表摘要
   - LLM History（v0.3）展示 parsed result（第 4 章；parsed-only）
8. **Trace 记录**：在上述关键节点写入 trace（state_received/prompt_rendered/llm_output/parsed...）。

#### 3.2.2 auto-run：指令列表执行循环与停止条件

**目标**：减少多次往返，让模型一次输出一段可执行指令列表，并在满足停止条件时停下等待新 state。

**v0.2 现状**

- auto-run 在 GUI 主线程状态机中工作：每次 state 满足触发条件就生成一次建议，完成后自动发送 **单条 action**，然后等待下一条 state（带超时）。

**v0.3 扩展（目标形态）**

- 对 `COMBAT`：LLM 输出 `InstructionList`，`CommandExecutor` 逐条发送命令：
  - 每发送一条命令后等待新 state（或至少等待关键字段变化），再决定继续/停止
  - 停止条件（必须实现）：
    - 抽牌发生（手牌/牌堆变化）
    - 怪物数量变化
    - 能量耗尽
    - `END`（必须单独命令，且发送后停止本段执行）

**并发与安全**

- 仍遵守单 in-flight：同一时刻只允许一个“建议生成/执行循环”占用控制权。
- 当用户关闭 auto-run 或发生错误：必须立即停止执行循环并释放 UI 控制（恢复 Command Input 可用）。

#### 3.2.3 Trace：一次调用的记录链路

一次“建议生成 +（可能的执行）”链路至少包含以下记录点（事件顺序可允许插入额外 debug 事件，但核心链路必须完整）：

1. `state_received`：收到用于决策的 state（before）
2. `routing_selected`：scene + provider/model/base_url（便于比较不同路由）
3. `prompt_rendered`：最终 prompt（建议 blob）
4. `llm_output`：raw 输出（reasoning/content；建议 blob）
5. `instructions_parsed`：解析结果（指令列表 + errors/stop_reason）
6. `command_sent`（0..N 次）：实际发送的命令（每条命令一个 `step_id`）
7. `state_received`：命令后的新 state（after，用于对照与停止条件判断）
8. `error/retry`：任何异常与重试（例如 intent=debug 导致 STATE 重拉）

其中：
- **`step_id` 以 `command_sent` 为主递增**（事实依据），并允许通过 `plan_id` 把“同一次 LLM 输出的指令列表”关联到多条 `command_sent`。

#### 3.2.4 Replay：trace → 回放展示/逐步重放

**目标**：从 trace 加载“命令序列 + 对照信息”，连接 CommunicationMod，让用户逐步确认并发送命令，等待新 state，再进入下一步。

**关键时序（每一步）**

1. 用户在 replay UI 选择 `run_id`，并可跳转到某个 `step_id`。
2. 系统连接 CommunicationMod（stdin 读 state，stdout 发命令）。
3. 等待 `ready_for_command == true && in_game == true`。
4. UI 显示下一条待执行命令（来自 trace 的 `command_sent.command`），等待用户确认。
5. 用户确认后发送命令到 stdout（协议一致）。
6. **等待下一条 state** 到达（带超时）；到达后展示对照：
   - trace 中记录的“当时 state(after)”（若存在）
   - 本次回放真实收到的 state
7. 若用户选择继续：进入下一步；若用户暂停/停止：释放控制权。

**暂停与接管（你特别要求）**

- replay 运行中用户可随时 `Pause/Stop`：
  - `Pause`：停止自动推进，但保持连接；允许用户在 Command Input 手动输入并发送命令（例如改用 LLM 建议）。
  - `Stop`：退出 replay 模式，恢复普通模式。

### 3.3 核心数据结构设计

本节定义 v0.3 新增的核心结构化数据对象，用于 trace/replay/路由/指令列表执行。

#### 3.3.1 TraceEvent / TraceSession（run_id、step_id、scene、provider/model、timing、payload）

**TraceSession（概念）**

- `run_id`: str（一次对局的全局标识）
- `started_at`: ISO 时间戳
- `provider_defaults/model_defaults`（可选，用于记录当局配置快照）

**TraceEvent（JSONL 每行）核心字段（建议）**

- `run_id`: str
- `ts`: ISO 时间戳
- `type`: str（例如 `state_received` / `prompt_rendered` / `llm_output` / `command_sent`）
- `scene`: str | null
- `plan_id`: str | null（同一次 LLM 输出的指令列表归属同一 plan）
- `step_id`: int | null
  - 规则：**仅 `command_sent` 事件必须有 step_id，且单调递增；其他事件可为空或引用最近 step**
- `provider`: str | null
- `model`: str | null
- `base_url`: str | null
- `duration_ms`: int | null（用于 LLM 调用/解析等阶段）
- `payload`: object（小字段直接放这里）
- `state_path/prompt_path/llm_output_path`: str | null（大对象引用，路径相对 trace 根目录）

**step_id 选择说明（你已确认）**

- step_id 以“实际发送命令”为准，最贴合 replay 的逐步执行与跳转需求。
- 为避免“一个 LLM 输出包含多条命令”导致链路断裂，引入 plan_id 把同一次输出关联到多个 step。

#### 3.3.2 SceneType 与路由配置结构

**SceneType**

- 取值至少包含：`COMBAT` / `COMBAT_REWARD` / `MAP`（可扩展到 `SHOP`/`EVENT` 等）
- 来源：`game_state.screen_type`，并允许在 `screen_type=NONE` 时通过 `room_phase` 推断（现有实现）

**RoutingConfig（建议结构）**

- `routing: { "<SCENE>": { "provider": "...", "model": "...", "base_url": "...", "temperature": ..., "max_tokens": ..., "timeout_seconds": ... } }`
- 默认：若某个 scene 未配置，则回退到全局默认 provider/model。

#### 3.3.3 InstructionList（commands + stop_reason + validation errors）

**InstructionList（概念结构）**

- `commands: list[str]`：规范化后的命令行（每条一行）
- `stop_reason: str | null`：模型声明或解析器推断的停止原因（例如 `ENERGY_EMPTY` / `END` / `DRAW_CHANGED`）
- `errors: list[str]`：解析/校验错误（非空时不得自动执行）

**与执行的关系**

- auto-run/replay 的事实依据仍然是 `command_sent`（stdout 实际输出），InstructionList 用于：
  - “计划层”（plan_id）
  - 执行前校验与展示
  - 复盘时解释“模型当时打算怎么做”

#### 3.3.4 DeckSummary（触发点、长度上限、注入策略）

**DeckSummary（概念结构）**

- `text: str`：摘要正文（<= ~2k token 级别）
- `updated_at`: ts
- `source_event`: str（例如 `COMBAT_REWARD` 选牌后）

**存储与 trace**

- v0.3 仅内存保存，但每次更新应写入 trace（blob），确保 replay 可看到当时的摘要内容。

### 3.4 Prompt 设计（按场景）

本节只定义 v0.3 需要的“场景差异点与硬约束”，具体 prompt 文本落在 `prompts/` 文件中，便于迭代。

#### 3.4.1 COMBAT

**目标**：输出可执行的指令列表，并严格遵守停止条件（抽牌/怪物变化/能量耗尽/END 单独命令）。

**关键输入**

- raw state JSON（当前 `PromptEngine._build_prompt` 会在 dynamic context 中注入 `state_json (raw, pretty)`）
- DeckSummary（若存在，作为附加上下文）
- 近期回合内历史建议（现有 `TurnHistoryBuffer` 已提供 recent suggestions）

**关键输出约束（v0.3）**

- 输出为“命令列表”（每行一个命令）；`END` 必须单独一行。
- 命令必须来自 `available_commands`（至少 verb 在其中）。
- 不能夹杂解释文本在命令行中（解释另起区域或由 trace 记录 raw 输出即可）。

#### 3.4.2 COMBAT_REWARD

**目标**：选牌/跳过（Skip）要结合构筑策略，避免无脑加牌；并在卡组发生变化后更新 DeckSummary。

**关键输出约束**

- 明确强调可 `SKIP`（当牌不适合时）。
- 对 reward UI 的特殊情况提示（避免把“只展示 relic 名称”等误当作二选一）。
- 输出需要包含“简短原因总结”，并写入 trace，供后续 MAP/COMBAT 复用上下文。

#### 3.4.3 MAP

**目标**：理解地图节点语义，给出路线选择，并产出可复用的“原因总结”。

**关键输入**

- map nodes（可能较大；必要时做摘要/截断）
- 当前资源与风险评估（HP、药水、遗物、DeckSummary）

**输出要求**

- 选择路线/节点（通过 `CHOOSE ...` 等可用命令）
- 输出简短“为什么这么走”的总结，并写入 trace，供下一次 MAP 选择引用。

#### 3.4.4 shared（静态规则/命令规范/输出格式）

shared 模板承载不随 state 变化的强约束：

- stdout 命令规范（命令动词、索引规则等）
- 输出格式约束（COMBAT 的指令列表规范）
- 思考优先级（避免知识注入过载，优先看关键 state 字段）

### 3.5 稳定性与兜底

v0.3 在“更强自动化（指令列表/执行）”的同时必须增强兜底，否则自动化会放大错误风险。

#### 3.5.1 intent=debug/非法：STATE 重拉策略

**目标**：当 state 中怪物 intent 异常时，不把脏数据直接喂给 LLM；先尝试重拉 state，仍失败则停止自动执行并提示。

**触发条件（建议）**

- COMBAT 场景下，任意怪物 intent 为：
  - `"debug"`，或
  - 不在允许集合/类型异常（例如不是 string / 空）

**处理流程（建议）**

- 在触发建议生成前检测 intent：
  - 若异常：发送 `STATE`（stdout）请求重拉
  - 重试有限次（例如 2-3 次，带短退避）
  - 若仍异常：停止 auto-run（并在 UI/trace 中记录明确错误）

说明：此逻辑应与单 in-flight 约束兼容（重拉期间不得并发触发新的建议生成）。

#### 3.5.2 解析失败/漂移：强校验、容错、降级策略（不盲打）

**原则**：宁可停下来让人接管，也不盲目执行不可信输出。

- **解析失败**：
  - 指令列表无法解析/含混合文本/命令不合法 → 不自动执行
  - trace 记录 raw 输出 + 解析错误；UI 提示用户手动操作或点击“刷新建议”
- **轻量容错（允许）**：
  - 去除代码块包裹、去除多余空行
  - 将 `END` 从同一行文本中提取为独立命令（若可确定性强）
- **强校验**：
  - 命令动词必须在 `available_commands` 中（case-insensitive）
  - 参数必须满足格式/索引范围（能校验的尽量校验；无法校验则要求用户确认）
- **降级路径**：
  - auto-run：立即停止并解锁手动 Command Input
  - replay：停在当前 step，让用户决定是否继续/跳过/手动输入命令

---

## 4. UI 设计（v0.3 变更点）

v0.3 的 UI 变更目标是“**可观察性（Observability）优先**”：提醒用户当前处于哪个 scene、LLM 看到的 prompt 是什么、LLM 实际输出了什么、我们解析成什么、以及**到底向游戏发送了哪些命令**。同时，为 Replay 提供一个“可控执行器”界面，让用户能用 trace 做逐步复盘与 debug。

**设计原则**

- **不污染 stdout（协议安全）**：所有 UI 文本、trace、日志都走文件/GUI；stdout 只输出 `ready` 与命令文本（见 1.2）。
- **主线程更新 UI**：任何 Tk widget 变更必须发生在 Tk main thread（沿用现状约束）。
- **模式互斥**：
  - `auto-run` 与 `Replay` **互斥**（Replay 期间不允许 auto-run 自动推进）。
  - Replay 的 `Paused` 状态允许用户“手动接管”（可用 Command Input 发命令）；`Running` 状态则锁定手动发送（避免双写命令）。
- **事实依据以 command_sent 为准**：UI 所展示的“执行链路”以 trace 中 `command_sent`（stdout 实际输出）为 source of truth（见 3.2/3.3）。

**落点选择（最小改动最大收益）**

- 右侧详情区 `StateView` 已经是一个 `ttk.Notebook`（含 `State JSON` / `LLM Prompt` / `Command History` / `Logs` / `Command Reference`）。v0.3 的新增 UI 主要以“**新增 Tab**”为主：
  - 新增 `LLM History` Tab（4.1）
  - 新增 `Replay` Tab（4.3）
- `Configure LLM` 入口仍复用底部 `LLMPanel` 的按钮，但弹窗扩展为“全局默认 + 按 Scene 覆盖”（4.2）

### 4.1 右侧新增 Tab：LLM 历史输出

**目标**：把 **parsed result（结构化解析结果）** 变成随时可查的历史列表，便于：

- 复盘：某一步为什么建议 `PLAY 2 0`？
- debug：解析失败/校验失败时，能直接看到 `errors[]`，便于修 prompt/解析器。

**位置与结构（建议）**

- 位置：`StateView.notebook` 新增 tab：`LLM History`
- 布局：左右分栏（类似 Command Reference 的 Tree + details 思路）
  - 左侧：历史列表（Treeview/Listbox），按时间倒序（最新在上）
  - 右侧：详情区（只显示 **parsed result** 的只读 Text）

**左侧列表最小字段**

- `ts`（完成时间）
- `scene`
- `status`：`OK | PARSE_ERROR | LLM_ERROR | SKIPPED`
- `provider/model`（仅用于排障；为必需字段，需展示）

**右侧详情展示内容（只保留 parsed result）**

- `COMBAT`：展示 `InstructionList`（命令逐行展示；同时展示 `stop_reason` 与 `errors[]`）
- 其他 scene：展示 v0.2 风格的 `action + reason`（v0.3 可逐步统一成 InstructionList，但不强制）

**交互（最小闭环）**

- 仅支持“列表选中 → 右侧展示”这一条交互路径；不提供筛选、复制等功能。

**与实时 UI 的关系**

- v0.2 已有 `LLMPanel` 的 “Thinking stream + reason”展示；v0.3 的 `LLM History` 关注**历史快照**与 trace 对齐，不替代实时面板。
- 数据来源优先级：
  - 若开启 trace：从 trace 构建/追加历史条目（保证可复盘一致性）
  - 若 trace 未开启（开发期）：也可以从内存事件追加（但 v0.3 目标是 trace 必开）

### 4.2 配置入口：按场景配置 model/provider 的 UI 方案

**目标**：保持 v0.2 的 “Test & Save” 体验，同时新增“按 Scene 路由”的覆盖配置；用户能清晰知道某个 scene 实际用的是哪套 provider/model。

**入口**

- 仍使用底部 `LLMPanel` 的 `Configure LLM` 按钮打开弹窗（现有 `ConfigDialog`）。

**弹窗结构（建议）**

- 在 `ConfigDialog` 内新增一个 `ttk.Notebook`（或等价分组 UI），至少包含两页：
  - **Global（默认配置）**：保持 v0.2 现有字段（provider/api_key/model/base_url/temperature/max_tokens/timeout）
  - **Routing by Scene（按场景覆盖）**：新增 v0.3 路由配置编辑

**Routing by Scene（最小可用）**

- 场景列表：至少 `COMBAT` / `COMBAT_REWARD` / `MAP`
- 每个 scene 一行（Treeview 或固定表单都可），字段：
  - `enabled`（是否覆盖；关闭则使用 Global 默认）
  - `provider`
  - `model`
  - （可选）`base_url`（若不同 provider 需要不同 endpoint；与 5.1 的配置结构对齐）
  - （可选）`temperature/max_tokens/timeout`（v0.3 可先只支持 provider/model；其余参数沿用 Global）

**有效配置预览（重要）**

- UI 必须能展示“Effective Config”（用户最终会用到的配置），例如当 scene 未覆盖时，显示为 `Global (provider/model)`。
- 该预览用于减少“我以为 COMBAT 用 gpt-4o，结果还是 deepseek-chat”的误解。

**Test & Save 的扩展**

- Global 页：保持现状测试逻辑（发一个极小 prevent prompt）。
- Routing 页：提供一个 `Test selected scene`：
  - 根据 “Effective Config” 构建 `LLMClient` 并测试
  - 仍使用后台线程 + `after()` 回到主线程更新 UI（沿用 v0.2 模式）

**限制（v0.3 明确写出来，避免误期望）**

- v0.3 可先保持“**单 API key**”模型：不同 provider 复用同一 API key 字段（由用户自行填入对应 provider 的 key）。
- 若未来需要“每个 provider 不同 key”，再扩展 config schema（放在 7.4 或后续迭代）。

### 4.3 Replay 页面（逐步回放与 debug）

**目标**：给用户一个“可控回放执行器”，基于 trace 加载整局链路，连接 CommunicationMod，按 `step_id` 逐步发送命令，并在每一步**等待新 state**，用于事后复盘与 debug（见 2.2.1、3.1.6、3.2.4）。

**位置**

- 位置：`StateView.notebook` 新增 tab：`Replay`
- 说明：v0.3 不要求做成独立进程工具；优先在现有 GUI 内完成（减少入口成本）。若后续需要 CLI replay runner，再在附录/后续迭代扩展。

**页面分区（建议）**

- 顶部工具条（controls）
  - Trace Run 选择：下拉选择 `trace_runs/<timestamp>-<run_id>/`（或 File Picker）
  - `Load` / `Reload`
  - `Start` / `Pause` / `Stop`
  - `Prev` / `Next`
  - `Jump to step_id`（Spinbox/Entry + Go）
  - `Force Next`（可选，见“等待策略”）
- 主体对照区（split view）
  - 左：Trace 侧（Expected）
    - `state(before)`（JSON 或关键字段摘要）
    - `prompt`
    - `llm_raw_output`
    - `parsed_instructions`
    - `command_to_send`（本步要发送的命令）
    - （可选）`state(after)`（trace 若能关联到下一 state）
  - 右：Live 侧（Actual）
    - 当前从 CommunicationMod 收到的 state（after）
    - ready/in_game/handshake 状态显示（复用 StatusBar 数据或复制一份）
    - （增强项）与 trace after state 的差异提示（v0.3 可先不做深度 diff）

**回放模式与互斥（重要）**

- 进入 Replay（Loaded/Running）后：
  - 禁止 `auto-run`（强制关闭/置灰）
  - `Running` 状态下禁用 `Command Input` 手动发送（避免双写）
- `Pause` 状态：
  - 允许用户接管：启用 `Command Input`
  - Replay 不自动推进；用户可手动发送任意命令（包括不在 trace 的命令）
  - UI 清晰标注“当前处于接管状态，本步之后的链路可能与 trace 不一致”

**发送前安全检查（最小要求）**

- 只有当 `ready_for_command == true && in_game == true` 时允许点击 `Next/Send`
- UI 必须明确展示“将要发送的命令文本”（一行字符串），并要求用户显式确认（按钮点击即确认）
- 若 trace 本步缺失命令（例如 LLM error 导致没有 `command_sent`），则该步只能 `Skip/Jump`，不能发送

**等待策略（你已确认的默认 + 可选增强）**

- 默认：发送命令后进入 `WAIT_NEXT_STATE`，**必须等待下一条 state** 才能进入下一步（与 3.1.6/3.2.4 对齐）
- 超时处理（建议）：
  - UI 提示 “waiting for next state… (N s)”
  - 按钮：
    - `Retry STATE`（发送 `STATE` 命令请求重拉；不改变 step_id）
    - `Force Next`（可选；跳过等待，直接进入下一步——用于调试卡住场景，风险由用户承担）
    - `Stop`

**Step 导航与命令包含策略（你已确认）**

- Trace 包含从 `START` 起的**全量命令**（便于从任意 step 跳转，UI 支持 jump）
- `step_id` 语义：每条实际发送到 stdout 的命令
- UI 的 step 导航以 `step_id` 为主键：
  - `Prev/Next`：移动到上/下一条 `command_sent`
  - `Jump`：直接定位到指定 step_id 并展示该 step 的对照信息

**Replay 与 LLM History 的联动**

v0.3 为保持 UI 简洁，Replay 与 LLM History **不做联动跳转**；两者分别解决“逐步回放执行”和“查看历史解析结果（parsed-only）”。

---

## 5. 配置与兼容性

本章定义 v0.3 的配置落盘与兼容性策略，确保：

- 多模型路由（按 scene）是**配置驱动**（见 3.1.2、4.2）
- 仍然保持 v0.2 的“单一调用栈（OpenAI Python SDK）+ 单 API key”简化面
- **v0.3 允许引入配置破坏性变更（不保证兼容旧 `llm_config.json`）**：以降低实现复杂度与歧义（见 5.3）

### 5.1 llm_config.json 扩展：scene → provider/model 映射

**现状（v0.2）**

- `llm_config.json` 是一个 JSON object（见 `config.py:save_llm_config`），字段为：
  - `provider` / `api_key` / `model` / `temperature` / `max_tokens` / `base_url` / `timeout_seconds`
- 环境变量可覆盖（见 `config.py:get_llm_config`）：
  - `STS_LLM_PROVIDER` / `STS_LLM_API_KEY` / `STS_LLM_MODEL` / `STS_LLM_TEMPERATURE` / `STS_LLM_MAX_TOKENS` / `STS_LLM_BASE_URL` / `STS_LLM_TIMEOUT_SECONDS`

**v0.3 扩展目标**

- v0.3 引入 `routing` 字段，用于按 Scene 覆盖 LLM 选择（scene → provider/model/base_url）。
- v0.3 的 Routing 最小闭环只需要覆盖：
  - `provider`
  - `model`
  - `base_url`（若该 provider 的 endpoint 与 Global 不同；例如不同 OpenAI-compatible 服务）
- `provider/model` 在 UI 中作为**必需且必须展示**字段（你已确认，见 4.1）。

**推荐 schema（v0.3）**

- 顶层为 global defaults（用于未配置 routing 的 scene 的 fallback）
- 新增：
  - `routing`: `{ "<SCENE>": { ... overrides ... } }`

示例（说明用；字段允许更少/更多，破坏性变更说明见 5.3）：

```json
{
  "provider": "glm",
  "api_key": "******",
  "model": "glm-4.5-airx",
  "temperature": 0.2,
  "max_tokens": 512,
  "base_url": "https://open.bigmodel.cn/api/paas/v4",
  "timeout_seconds": 240.0,
  "routing": {
    "COMBAT": {
      "provider": "deepseek",
      "model": "deepseek-reasoner",
      "base_url": "https://api.deepseek.com/v1"
    },
    "COMBAT_REWARD": {
      "provider": "openai",
      "model": "gpt-4o-mini",
      "base_url": "https://api.openai.com/v1"
    },
    "MAP": {
      "provider": "glm",
      "model": "glm-4.5-airx",
      "base_url": "https://open.bigmodel.cn/api/paas/v4"
    }
  }
}
```

**解析与生效规则（实现约束）**

- “Effective Config” 计算：
  - 先取 Global 默认（顶层字段）
  - 若 `routing[scene]` 存在，则用其中提供的字段覆盖 Global（只覆盖出现的字段）
- 环境变量覆盖优先级：
  - v0.3 仍保留 v0.2 行为：环境变量覆盖**Global**默认值
  - v0.3 不引入 `STS_LLM_ROUTING_*` 这类环境变量（避免表面积爆炸）
- Scene key 约定：
  - 以 `SceneType` 的字符串值为 key（例如 `COMBAT` / `COMBAT_REWARD` / `MAP`）
  - 未识别 scene 或拼写错误的 entry：忽略（并写入日志/trace 的 warning）

### 5.2 Qwen provider 接入约定（OpenAI-compatible）

**目标**：新增 `qwen` provider，同时保持“OpenAI Python SDK 统一调用”强约束（见 1.2）。

**配置约定**

- `provider: "qwen"`
- `base_url`: Qwen 的 OpenAI-compatible endpoint（由 UI 提供默认值，用户可手动修改）
- `model`: Qwen 模型名（由 UI 提供默认值，用户可手动修改）
- 其余参数（`temperature/max_tokens/timeout_seconds`）与其他 provider 一致

**调用栈约定**

- Qwen 与 `deepseek/openai/glm` 一样，都通过 OpenAI Python SDK 的 `base_url + api_key + model` 来接入。
- 不允许引入 provider-specific SDK 或手写 HTTP 请求逻辑（强约束复述）。

**UI/测试约定**

- `Configure LLM`：
  - Global 页可选择 `qwen` 并 Test & Save
  - Routing 页可把某个 scene 路由到 `qwen`，并 Test selected scene
- “Test” 的测试 prompt 必须极小（避免 token 浪费），并以“能成功返回”作为连通性判断。

**参考链接**

- Qwen 官方开源仓库：见 2.3 的链接（同一处复用）
- OpenAI Python SDK：见 2.3 的链接（同一处复用）

### 5.3 配置破坏性变更与迁移说明

v0.3 **不要求向后兼容** v0.2 的 `llm_config.json`。为减少实现分支与歧义（尤其是“旧字段 + 新 routing + 环境变量覆盖”的组合），本迭代允许做破坏性变更：

- **读取策略**：只保证能读 v0.3 schema；遇到不符合 schema 的配置，直接报错并提示用户重新配置（或删除本地 `llm_config.json` 让 GUI 重新生成）。
- **写入策略**：GUI 保存时始终写出 v0.3 schema（包含 `routing` 字段，且 routing 至少覆盖 `COMBAT/COMBAT_REWARD/MAP` 的 `provider/model/base_url`）。
- **迁移建议（最小化）**：
  - 用户可手动保留旧的 `api_key`，其余字段建议由 GUI 重新填写并 Test & Save。

---

## 6. 任务拆解（Milestones / Task Breakdown）

本节的目标是把 v0.3 的实现拆成“**可按顺序交付**”的小任务，每个任务都有明确交付物与最小验收点。风格参考 v0.2 的 `## 5`。

### 6.1 拆解原则

- **小步可交付**：每个任务尽量独立，完成后应能在本地跑通最小闭环（即使功能不完整，也要可观察/可回滚）。
- **先底座后体验**：优先把 Trace/数据结构/路由底座打稳，再做 UI（避免 UI 先行导致协议与时序反复重构）。
- **协议安全优先**：任何新功能都必须保证 stdout 仍只输出 `ready` 与命令文本（见 1.2）。
- **单并发假设不破坏**：保持“单 in-flight”前置（见 1.3），避免引入并发导致 trace/replay 关联复杂化。
- **Replay 以可控为第一优先级**：Replay 的“逐步发送 + 等待 state + 可暂停接管”是强约束（见 3.2.4/4.3）。

### 6.2 任务概览表（按顺序）

| Task ID | 任务名称 | 对应目标/功能点 | 主要交付物（示例） | 最小验收点 |
|---|---|---|---|---|
| T1 | TraceRecorder 落盘底座 | Trace Logging / Replay 数据源 | `trace_runs/<run>/events.jsonl` + `blobs/`；TraceEvent schema | 能稳定写入 `state_received/prompt_rendered/llm_output/instructions_parsed/command_sent` |
| T2 | Scene Router + RoutingConfig | Multi-model routing | `llm_config.json` 增加 `routing`；读取与 Effective Config | 能按 scene 选择 provider/model/base_url，并写入 trace |
| T3 | Prompt 资产补齐（3 场景） | Prompt 强化（COMBAT/REWARD/MAP） | `prompts/combat_reward/`、`prompts/map/`、`prompts/combat/` 更新 | 能渲染 3 场景 prompt 且长度受控 |
| T4 | InstructionList 解析与校验 | COMBAT 指令列表 | `InstructionListParser` + 基础校验 | 能从输出中提取命令行列表；解析失败不盲打 |
| T5 | 指令列表执行器（auto-run） | COMBAT 执行与 stop 条件 | `CommandExecutor`（逐条发送 + 等待 state） | 满足 END 单独命令 + 停止条件（抽牌/怪物/能量/END） |
| T6 | intent=debug/非法兜底 | 稳定性兜底 | intent 检测 + `STATE` 重拉有限重试 | intent 异常时不会调用 LLM，能重拉/停止 |
| T7 | GUI：LLM History Tab（纯展示 parsed） | 可观察性（parsed result） | `StateView` 新增 tab + 简单列表/详情 | 能浏览历史 parsed result（含 errors/stop_reason） |
| T8 | GUI：Routing 配置页 | 按场景配置模型 | `ConfigDialog` 增加 routing 页 + 保存 | 能编辑并保存 `routing[scene].provider/model/base_url` |
| T9 | Qwen provider 接入 | 新 provider | `LLMProvider` 增加 `qwen`；默认 base_url/model；Test & Save | 能 Test & Save 成功并正常调用 |
| T10 | Replay Tab + 回放控制器 | Replay | trace 加载索引 + Replay UI + 逐步发送 | 能加载 trace，连接 CommunicationMod，按 step_id 手动 next 并等待 state |

### 6.3 逐任务详细说明

> 说明：本小节写“实现要点 + 影响文件 + 验收方法”。文件名为示例，最终以实现时的实际落点为准。

##### T1：TraceRecorder 落盘底座

- **目标**：实现结构化 trace 落盘，作为 Replay 的唯一数据源。
- **实现要点**：
  - 每局一个目录：`trace_runs/<timestamp>-<run_id>/events.jsonl + blobs/`
  - 事件顺序满足 `state → prompt → llm_output → parsed → command_sent`
  - `command_sent` 事件递增 `step_id`（每条命令一个 step）
- **验收方法**：跑一段简单流程后检查目录存在、JSONL 可读且事件链路齐全。

##### T2：Scene Router + RoutingConfig

- **目标**：按 scene 选择 provider/model/base_url，并把最终选择写入 trace。
- **实现要点**：
  - 读取 `llm_config.json.routing[scene]` 覆盖 Global
  - 在 SuggestionGenerator 内部选择对应 `LLMClient`（见 3.1.2）
- **验收方法**：对同一局在不同 scene 切换时，trace 记录的 provider/model 按配置变化。

##### T3：Prompt 资产补齐（COMBAT/COMBAT_REWARD/MAP）

- **目标**：补齐 3 场景 prompt 资产与 shared 规则，确保可迭代。
- **实现要点**：
  - `COMBAT` 输出指令列表规范与 stop 条件
  - `COMBAT_REWARD` 强化 Skip 与 DeckSummary 注入
  - `MAP` 强化路线语义与原因总结
- **验收方法**：UI 的 LLM Prompt tab 能看到 3 场景渲染结果且无明显缺字段。

##### T4：InstructionList 解析与校验

- **目标**：把 LLM 输出解析为 `InstructionList`，并对非法输出做强校验。
- **实现要点**：
  - 抽取“命令行列表”（逐行）
  - 校验 verb 必须在 available_commands（能校验的尽量校验）
  - 解析失败时：errors 非空，禁止 auto-run
- **验收方法**：用几组坏输出（夹杂解释、END 不单独一行）验证能报错并停止执行。

##### T5：指令列表执行器（auto-run）

- **目标**：在 COMBAT 下逐条执行命令，并保证“每条命令发送后必须等待下一条 state”。
- **实现要点**：
  - 每条命令发送后必须等待新 state
  - **停止时机交给 LLM**：LLM 通过 `action_list` 的长度与内容来决定何时停止（例如包含 `END`，或只给出一条命令等）
  - 客户端侧只做安全护栏（例如 `ready_for_command/in_game` gating），不实现“抽牌/怪物变化/能量耗尽”等 stop-rule 判定
  - 说明：若后续仍需在 prompt 中表达“能量耗尽”的概念，更准确的表述是：\n    - **无法继续出牌**：当前能量 < 当前手牌中最小的可打出牌的能量消耗（忽略因目标/状态限制而不可打出的牌）
- **验收方法**：在战斗中观察 auto-run 不会连发，且能按 LLM 提供的 `action_list` 逐条执行（每条命令后等待新 state）。

##### T6：intent=debug/非法兜底

- **目标**：发现 intent 异常时重拉 state，避免把脏数据喂给 LLM。
- **验收方法**：模拟 intent=debug，确认不会触发 LLM，能发送 STATE 并在失败时停住。

##### T7：GUI：LLM History Tab（parsed-only）

- **目标**：提供历史 parsed result 的浏览能力（不做筛选/复制）。
- **验收方法**：生成多次建议后，能在 tab 中点选查看不同 parsed result。

##### T8：GUI：Routing 配置页

- **目标**：在 Configure LLM 弹窗里支持 routing 编辑与保存。
- **验收方法**：配置后重启仍生效；不同 scene 的 Effective Config 发生变化。

##### T9：Qwen provider 接入

- **Won't Do in this iteration**: 当前的两个模型已经足够好用了。
- **目标**：新增 `qwen` provider 并保持 OpenAI SDK 统一调用。
- **验收方法**：Test & Save 通过；正常生成一次建议。

##### T10：Replay Tab + 回放控制器

- **目标**：从 trace 读取命令序列，连接 CommunicationMod，逐步手动发送并等待 state。
- **验收方法**：选择一个 trace run，能从任意 step_id 开始 next，且不满足 ready/in_game 时禁止发送。

---

## 7. 验收与测试计划（对齐 v0.3 DoD）

本章提供 v0.3 的验收与手测清单，目标是让每个关键能力都能以“可重复的步骤”验收通过。原则：

- **协议安全优先**：stdout 不被污染（仅 `ready` 与命令文本）
- **先可观测再自动化**：先保证 Trace/LLM History/Logs 能支撑定位问题，再放大 auto-run/replay 的自动/半自动能力
- **验收聚焦强范围**：`COMBAT` / `COMBAT_REWARD` / `MAP`（`SHOP/EVENT` 仅保证架构可扩展）

### 7.1 Prompt 强化三场景验收用例

覆盖：`COMBAT` / `COMBAT_REWARD` / `MAP`。验收方式以“生成建议 → 查看 parsed result →（必要时）手动执行命令”三步为主。

#### 7.1.1 COMBAT_REWARD（选牌/跳过）

- **前置条件**：进入战斗奖励界面；`ready_for_command == true`；choice_list/奖励卡牌可见。
- **步骤**：
  - 点击 `Refresh Suggestion` 生成建议（或 auto-run 触发）。
  - 在 `LLM History`/LLM Panel 查看 parsed result。
  - 若需执行，手动发送 `CHOOSE ...` 或 `SKIP`。
- **期望**：
  - 输出为可执行命令（`CHOOSE ...` 或 `SKIP`），不夹杂解释文本在命令行中。
  - 理由体现“可以 Skip、卡组不宜膨胀”的意识，并与当前资源/构筑方向一致（DeckSummary 生效时应体现策略延续）。

#### 7.1.2 MAP（路线选择）

- **前置条件**：进入地图界面；`ready_for_command == true`。
- **步骤**：
  - 生成建议并查看 parsed result。
  - 手动发送相应 `CHOOSE ...` 命令（或在 auto-run 中触发并观察执行）。
- **期望**：
  - 输出为可执行路线/节点选择命令（通常为 `CHOOSE ...`）。
  - 理由能解释风险/收益权衡（精英/篝火/商店/事件/普通战斗的取舍），并体现延续性（若实现“历史原因总结”，则能引用/沿用）。

#### 7.1.3 COMBAT（战斗，指令列表）

- **前置条件**：战斗中；`ready_for_command == true`；`in_game == true`。
- **步骤**：
  - 生成建议并确认 parsed result 为 `InstructionList`（或 v0.3 的等价结构）。
  - 开启 auto-run 观察执行；或手动逐条发送其中命令。
- **硬约束期望**：
  - **`END` 永远是单独命令**（单独一行/单独条目）。
  - 执行必须满足 stop 条件：抽牌变化/怪物数量变化/能量耗尽/END 任一命中则停止本轮执行，等待下一次 state 再继续。
  - 解析失败/校验失败时不得盲打：停止 auto-run 并提示用户接管（见 3.5.2）。

### 7.2 Trace 完整性检查清单（最小必记字段）

**目标**：保证 trace 足以支撑 replay/复盘，并能把一次调用的“输入→输出→执行”链路串起来。

#### 7.2.1 目录结构（每局一个目录）

- `trace_runs/<timestamp>-<run_id>/`
  - `events.jsonl`
  - `blobs/`（state/prompt/raw output 等大对象文件）

#### 7.2.2 事件序列（最小闭环）

一次“建议生成 +（可能）执行”链路至少应出现（允许插入额外 debug/error 事件）：

- `state_received`（before）
- `routing_selected`（scene + provider/model/base_url）
- `prompt_rendered`（prompt_path）
- `llm_output`（llm_output_path）
- `instructions_parsed`（parsed payload：commands/stop_reason/errors）
- `command_sent`（0..N 次；每条命令一个 step_id）
- `state_received`（after；用于对照与 stop 条件）

#### 7.2.3 TraceEvent 必记字段（最小）

- `run_id`（str）
- `ts`（ISO 时间戳）
- `type`（事件类型）
- `scene`（routing/llm_output/parsed/command_sent 中必须存在）
- `provider` / `model` / `base_url`（routing_selected 与 llm_output 中必须存在）
- `plan_id`（llm_output/parsed/command_sent 中必须存在）
- `step_id`（仅 `command_sent` 必须存在，且单调递增）
- 大对象引用：`state_path/prompt_path/llm_output_path`（至少覆盖 state/prompt/raw）

#### 7.2.4 一致性检查（人工/脚本均可）

- `events.jsonl` 可逐行 JSON parse。
- `*_path` 在 trace 目录内可读（相对路径有效）。
- `step_id` 单调递增（不允许回退）。
- 若某 `plan_id` 的 `instructions_parsed.errors` 非空，则不应出现该 `plan_id` 的自动执行 `command_sent`（除非是显式“用户接管”命令，并在 trace 中标注来源）。

### 7.3 intent=debug 兜底回归用例

**目标**：当 COMBAT 场景出现 `intent=debug`/非法 intent 时，不把脏数据喂给 LLM；先重拉 state，仍失败则停止执行并提示接管。

- **步骤**：
  - 进入 COMBAT，复现 intent 异常（通过异常局/回放数据）。
  - 触发建议生成（手动 Refresh 或 auto-run）。
- **期望**：
  - intent 异常时不调用 LLM（trace 中无 llm_output 或明确记录为 skipped/error）。
  - 会发送 `STATE` 进行有限次重拉（trace/logs 可见 retry）。
  - 重拉后：
    - 若 intent 恢复正常：继续建议生成
    - 若仍异常：停止 auto-run 并提示用户手动操作（不盲打）

### 7.4 GUI：LLM History Tab 手测清单

**目标**：LLM History 是“parsed result 历史浏览器”，只做最小展示（不筛选/不复制）。

- **检查项**：
  - 右侧 `StateView.notebook` 中存在 `LLM History` Tab。
  - 产生至少 3 次建议后，列表中出现多条记录（按时间倒序）。
  - 每条记录展示字段：`ts`、`scene`、`status`、`provider/model`（必需）。
  - 点击任意记录，右侧详情区展示 parsed result：
    - `COMBAT`：InstructionList（逐行命令）+ `stop_reason` + `errors[]`
    - 其他 scene：`action + reason`
  - 若解析失败：`status=PARSE_ERROR` 且详情区可见 `errors[]`。

### 7.5 多模型路由与 Qwen 连通性测试

**目标**：routing 生效 + Qwen provider 接入可用（仍坚持 OpenAI SDK 统一调用）。

#### 7.5.1 路由生效（scene → provider/model/base_url）

- **前置条件**：在 Configure LLM 的 routing 页配置：
  - `COMBAT` 使用 A provider/model/base_url
  - `MAP` 使用 B provider/model/base_url
- **步骤**：
  - 分别进入 COMBAT 与 MAP，触发建议生成
  - 在 trace 的 `routing_selected` 或 UI 的 provider/model 展示中观察最终生效的 provider/model
- **期望**：
  - 不同 scene 的 provider/model/base_url 与配置一致
  - trace 中记录的 provider/model/base_url 与实际调用一致

#### 7.5.2 Qwen provider Test & Save

- **步骤**：
  - provider 选择 `qwen`，填写 `api_key/base_url/model`
  - 点击 Test & Save
- **期望**：
  - 能成功测试并保存
  - 实际生成一次建议成功（至少能得到一条有效 parsed result）

### 7.6 Replay 回放验收与手测清单

**目标**：Replay 能加载 trace，并连接 CommunicationMod 做“可控逐步执行”（每条命令一个 step_id；发送后等待下一条 state）。

#### 7.6.1 trace 加载与索引

- **步骤**：选择一个 `trace_runs/<run>/` 目录并点击 Load。
- **期望**：
  - 能解析 `events.jsonl`
  - 能建立 `command_sent(step_id)` 的索引，用于 `Prev/Next/Jump`

#### 7.6.2 安全护栏（ready/in_game gating）

- **步骤**：在 `ready_for_command != true` 或 `in_game != true` 时尝试 Next/Send。
- **期望**：按钮禁用或提示“不允许发送”。

#### 7.6.3 逐步执行（默认等待策略）

- **步骤**：点击 Next 发送当前 step 的命令。
- **期望**：
  - 发送后进入 `WAIT_NEXT_STATE`
  - 只有收到下一条 state 后才允许继续下一步

#### 7.6.4 超时与恢复

- **步骤**：模拟“长时间收不到 state”。
- **期望**：
  - 提供 `Retry STATE`（发送 `STATE`，不改变 step）
  - 提供 `Stop`
  - （若实现）`Force Next`：跳过等待继续，并明确提示风险

#### 7.6.5 Pause/接管

- **步骤**：Running 状态下点击 Pause。
- **期望**：
  - Replay 停止推进
  - Command Input 恢复可用（允许用户手动发命令接管）
  - UI 提示“接管后链路可能与 trace 不一致”

### 7.7 任务—验收映射（Task → DoD）

本节用于把“实现任务（第 5 章）”与“验收项（第 6 章）”对齐，确保每个任务都有明确的验收落点。

| Task ID | 主要验收落点（章节） | 说明 |
|---|---|---|
| T1 | 7.2、7.6 | Trace 完整性是 Replay 的前置条件 |
| T2 | 7.5 | 路由配置与连通性测试（含 provider/model/base_url） |
| T3 | 7.1 | 三场景 prompt 强化用例 |
| T4 | 7.1、7.2 | 解析正确性影响执行与 trace 记录 |
| T5 | 7.1 | COMBAT 指令列表 stop 条件与 END 规则 |
| T6 | 7.3 | intent=debug/非法兜底回归 |
| T7 | 7.4 | LLM History（parsed-only）手测清单 |
| T8 | 7.5 | GUI 配置 routing + 保存 + 生效 |
| T9 | 7.5 | Qwen provider 接入与 Test & Save |
| T10 | 7.6 | Replay 逐步回放（连接 CM、等待 state、暂停/接管） |

---

## 8. 风险与开放问题（Risks / Open Questions）

本章列出 v0.3 的主要工程风险与缓解策略，便于实现阶段做取舍与排障。

### 8.1 prompt 变长导致上下文挤压

**风险**：怪物知识/DeckSummary/路线原因总结叠加后，prompt 可能过长，挤掉关键 state 字段，导致模型误判。

**缓解策略**

- KV-cache 友好结构：静态规则在前，动态 state 在后（见 2.1）。
- 长度护栏：超过上限时优先裁剪“参考知识/历史”，不裁剪关键 state。
- prompt 中明确“思考优先级”：先看能量/手牌/怪物 intent/可用命令。

### 8.2 指令列表解析鲁棒性

**风险**：模型输出漂移（夹杂解释/代码块/END 不单独一行）导致解析不稳，若误执行会放大风险。

**缓解策略**

- 强校验 + 不盲打（见 3.5.2）。
- 有限容错：去代码块、去空行、可确定地抽取 END 成独立命令。
- 记录 raw 输出与解析错误到 trace，驱动 prompt/解析器迭代。

### 8.3 多模型行为不一致

**风险**：不同 provider/model 输出风格差异放大解析难度与行为不一致，尤其 COMBAT 指令列表。

**缓解策略**

- 输出格式约束放入 shared 静态规则，尽量统一风格。
- 解析器以“命令行提取”为核心，降低对自然语言格式的依赖。
- 用 trace 对比不同路由的耗时、错误率与输出稳定性。

### 8.4 Qwen endpoint 细节待确认

**风险**：Qwen 的 OpenAI-compatible 细节（base_url、模型名、速率限制、错误码）可能与其他 provider 存在差异，导致 Test & Save/调用失败。

**缓解策略**

- endpoint/model 作为配置项（GUI 可编辑，不 hardcode）。
- Test & Save 使用极小 prompt，优先验证连通性与鉴权。
- provider 差异通过“配置默认值 + 错误信息展示”收敛，避免引入多套调用栈（仍坚持 OpenAI SDK）。

---

## 附录

本附录提供 Trace/指令列表/场景判定的示例，便于实现与 debug。

### 附录 A. Trace 文件示例（目录结构 / JSONL 示例）

**目录结构（示例）**

```
trace_runs/
  20251226-120102-run_9f3a1c/
    events.jsonl
    blobs/
      state_00012.json
      prompt_plan_a3b2.md
      llm_raw_plan_a3b2.txt
```

**events.jsonl（示例片段）**

```json
{"run_id":"run_9f3a1c","ts":"2025-12-26T12:01:05.123Z","type":"state_received","scene":"COMBAT","plan_id":"plan_a3b2","state_path":"blobs/state_00012.json"}
{"run_id":"run_9f3a1c","ts":"2025-12-26T12:01:05.456Z","type":"routing_selected","scene":"COMBAT","plan_id":"plan_a3b2","provider":"deepseek","model":"deepseek-reasoner","base_url":"https://api.deepseek.com/v1"}
{"run_id":"run_9f3a1c","ts":"2025-12-26T12:01:05.789Z","type":"prompt_rendered","scene":"COMBAT","plan_id":"plan_a3b2","prompt_path":"blobs/prompt_plan_a3b2.md"}
{"run_id":"run_9f3a1c","ts":"2025-12-26T12:01:07.012Z","type":"llm_output","scene":"COMBAT","plan_id":"plan_a3b2","provider":"deepseek","model":"deepseek-reasoner","duration_ms":1223,"llm_output_path":"blobs/llm_raw_plan_a3b2.txt"}
{"run_id":"run_9f3a1c","ts":"2025-12-26T12:01:07.034Z","type":"instructions_parsed","scene":"COMBAT","plan_id":"plan_a3b2","payload":{"commands":["PLAY 1 0","END"],"stop_reason":"END","errors":[]}}
{"run_id":"run_9f3a1c","ts":"2025-12-26T12:01:07.120Z","type":"command_sent","scene":"COMBAT","plan_id":"plan_a3b2","step_id":12,"payload":{"command":"PLAY 1 0"}}
{"run_id":"run_9f3a1c","ts":"2025-12-26T12:01:07.880Z","type":"state_received","scene":"COMBAT","plan_id":"plan_a3b2","state_path":"blobs/state_00013.json"}
```

说明：

- `step_id` 只出现在 `command_sent`，并单调递增（每条命令一个 step）。
- `plan_id` 把同一次 LLM 输出与后续多条命令关联起来。

### 附录 B. 指令列表输出规范示例

**适用范围**：`COMBAT` 场景。

**规范**

- 输出为“命令列表”，每行一条命令（exact command line）。
- **`END` 必须单独一行**。
- 命令必须来自 `available_commands`（至少 verb 必须匹配）。
- 不要在命令行中夹杂解释文本。

**示例**

```
PLAY 1 0
POTION use 0
END
```

### 附录 C. 场景字段映射表（state → scene 判定依据）

v0.3 的 scene 判定沿用现有实现（见 `suggestion_generator.py:_infer_scene_type`），核心规则如下：

| 输入字段 | 判定规则 | scene 输出 |
|---|---|---|
| `game_state.screen_type` | 非空且不等于 `"NONE"` 时，直接使用其大写值 | 例如 `MAP` / `COMBAT_REWARD` / `SHOP` / `EVENT` |
| `game_state.screen_type == "NONE"` | 若 `game_state.room_phase == "COMBAT"` | `COMBAT` |
| 其他情况 | 无法推断 | `NONE` |

说明：

- Routing 的 key 使用该 scene 字符串（例如 `COMBAT/COMBAT_REWARD/MAP`）。
- v0.3 强验收覆盖 `COMBAT/COMBAT_REWARD/MAP`；`SHOP/EVENT` 保留为可扩展场景（见 1.1）。


