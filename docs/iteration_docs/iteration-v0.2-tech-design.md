# Iteration v0.2 - Technical Design（LLM 智能建议与游戏知识库集成）

- **版本号**：v0.2
- **文档状态**：草案
- **关联目标文档**：`docs/iteration_docs/iteration-v0.2-goals.md`
- **文档时间**：2025-12-17

---

## 目录（Table of Contents）

- [Iteration v0.2 - Technical Design（LLM 智能建议与游戏知识库集成）](#iteration-v02---technical-designllm-智能建议与游戏知识库集成)
  - [目录（Table of Contents）](#目录table-of-contents)
  - [1. 概述](#1-概述)
    - [1.1 目标与非目标（Scope / Non-goals）](#11-目标与非目标scope--non-goals)
    - [1.2 关键约束与假设](#12-关键约束与假设)
    - [1.3 术语与约定](#13-术语与约定)
  - [2. 技术选型（Tech Stack \& Rationale）](#2-技术选型tech-stack--rationale)
    - [2.1 总体架构扩展](#21-总体架构扩展)
    - [2.2 技术栈清单（v0.2 新增）](#22-技术栈清单v02-新增)
    - [2.3 LLM API 选择与对比](#23-llm-api-选择与对比)
    - [2.4 知识库存储格式](#24-知识库存储格式)
    - [2.5 提示词模板引擎设计](#25-提示词模板引擎设计)
    - [2.6 UI 增强方案](#26-ui-增强方案)
    - [2.7 数据流转扩展](#27-数据流转扩展)
      - [2.7.1 外部数据流（新增 LLM API 调用）](#271-外部数据流新增-llm-api-调用)
      - [2.7.2 内部数据流（新增模块通信）](#272-内部数据流新增模块通信)
      - [2.7.3 关键数据对象/队列（新增）](#273-关键数据对象队列新增)
    - [2.8 并发与通信模型扩展](#28-并发与通信模型扩展)
      - [2.8.1 LLM 异步调用线程](#281-llm-异步调用线程)
      - [2.8.2 知识库加载与缓存](#282-知识库加载与缓存)
      - [2.8.3 消息队列扩展](#283-消息队列扩展)
    - [2.9 配置与启动约定扩展](#29-配置与启动约定扩展)
      - [2.9.1 LLM 配置管理](#291-llm-配置管理)
      - [2.9.2 知识库路径配置](#292-知识库路径配置)
      - [2.9.3 启动顺序调整](#293-启动顺序调整)
  - [3. 系统设计（Architecture）](#3-系统设计architecture)
    - [3.1 进程边界与数据流扩展](#31-进程边界与数据流扩展)
      - [3.1.1 新增外部服务边界（LLM API）](#311-新增外部服务边界llm-api)
      - [3.1.2 数据流方向扩展](#312-数据流方向扩展)
      - [3.1.3 关键时序（LLM 建议生成）](#313-关键时序llm-建议生成)
    - [3.2 模块划分（v0.2 新增）](#32-模块划分v02-新增)
      - [3.2.1 新增模块列表](#321-新增模块列表)
      - [3.2.2 模块依赖关系](#322-模块依赖关系)
      - [3.2.3 模块间通信](#323-模块间通信)
    - [3.3 关键时序（Handshake / Loop 扩展）](#33-关键时序handshake--loop-扩展)
      - [3.3.1 LLM 建议生成时序](#331-llm-建议生成时序)
      - [3.3.2 知识库加载时序](#332-知识库加载时序)
      - [3.3.3 种子记录时序](#333-种子记录时序)
    - [3.4 状态刷新与性能策略扩展](#34-状态刷新与性能策略扩展)
      - [3.4.1 LLM 建议生成触发条件](#341-llm-建议生成触发条件)
      - [3.4.2 建议缓存与节流策略](#342-建议缓存与节流策略)
      - [3.4.3 知识库查询性能优化](#343-知识库查询性能优化)
      - [3.4.4 状态刷新与 UI 渲染优化（继承 v0.1）](#344-状态刷新与-ui-渲染优化继承-v01)
    - [3.5 错误处理策略扩展](#35-错误处理策略扩展)
      - [3.5.1 LLM API 调用失败](#351-llm-api-调用失败)
      - [3.5.2 知识库加载失败](#352-知识库加载失败)
      - [3.5.3 提示词模板渲染失败](#353-提示词模板渲染失败)
      - [3.5.4 种子解析失败](#354-种子解析失败)
      - [3.5.5 继承 v0.1 的错误处理](#355-继承-v01-的错误处理)
  - [4. UI 设计（对应 v0.2 原型）](#4-ui-设计对应-v02-原型)
    - [4.1 顶部状态栏增强](#41-顶部状态栏增强)
    - [4.2 LLM 建议交互面板](#42-llm-建议交互面板)
      - [4.2.1 建议展示区域](#421-建议展示区域)
      - [4.2.2 交互按钮](#422-交互按钮)
      - [4.2.3 状态指示](#423-状态指示)
    - [4.3 LLM 配置对话框](#43-llm-配置对话框)
      - [4.3.1 配置项设计](#431-配置项设计)
      - [4.3.2 配置持久化](#432-配置持久化)
    - [4.4 种子显示区域](#44-种子显示区域)
    - [4.5 知识库状态指示](#45-知识库状态指示)
  - [5. 任务拆解（Milestones / Task Breakdown）](#5-任务拆解milestones--task-breakdown)
    - [5.1 拆解原则](#51-拆解原则)
    - [5.2 任务概览表（按顺序）](#52-任务概览表按顺序)
    - [5.3 逐任务详细说明](#53-逐任务详细说明)
      - [T1：知识库模块设计与实现](#t1知识库模块设计与实现)
      - [T2：LLM 客户端基础](#t2llm-客户端基础)
      - [T3：提示词模板引擎](#t3提示词模板引擎)
      - [T4：建议生成器](#t4建议生成器)
      - [T5：种子记录机制](#t5种子记录机制)
      - [T6：LLM 建议面板 UI](#t6llm-建议面板-ui)
      - [T7：LLM 配置对话框 UI](#t7llm-配置对话框-ui)
      - [T8：主入口整合与测试](#t8主入口整合与测试)
  - [6. 验收与测试计划（对齐 Definition of Done）](#6-验收与测试计划对齐-definition-of-done)
    - [6.1 LLM 配置与连接验证（对应 DoD 1）](#61-llm-配置与连接验证对应-dod-1)
    - [6.2 实时建议生成验证（对应 DoD 2）](#62-实时建议生成验证对应-dod-2)
    - [6.3 建议交互执行验证（对应 DoD 3）](#63-建议交互执行验证对应-dod-3)
    - [6.4 游戏知识库集成验证（对应 DoD 4）](#64-游戏知识库集成验证对应-dod-4)
    - [6.5 流派策略支持验证（对应 DoD 5）](#65-流派策略支持验证对应-dod-5)
    - [6.6 种子记录验证（对应 DoD 6）](#66-种子记录验证对应-dod-6)
    - [6.7 场景化提示词验证（对应 DoD 7）](#67-场景化提示词验证对应-dod-7)
    - [6.8 错误处理验证（对应 DoD 8）](#68-错误处理验证对应-dod-8)
    - [6.9 回归清单（防协议污染 / UI 不冻结 / 性能）](#69-回归清单防协议污染--ui-不冻结--性能)
  - [7. 风险与开放问题（Risks / Open Questions）](#7-风险与开放问题risks--open-questions)
    - [7.1 风险与应对](#71-风险与应对)
      - [7.1.1 API 成本与控制](#711-api-成本与控制)
      - [7.1.2 响应延迟影响体验](#712-响应延迟影响体验)
      - [7.1.3 知识库完整性与更新](#713-知识库完整性与更新)
      - [7.1.4 提示词工程复杂性](#714-提示词工程复杂性)
      - [7.1.5 种子获取可靠性](#715-种子获取可靠性)
      - [7.1.6 跨平台配置管理](#716-跨平台配置管理)
      - [7.1.7 继承 v0.1 的风险（部分缓解）](#717-继承-v01-的风险部分缓解)
    - [7.2 待决问题（v0.2 暂不处理，后续迭代考虑）](#72-待决问题v02-暂不处理后续迭代考虑)

---

## 1. 概述

### 1.1 目标与非目标（Scope / Non-goals）

基于 `iteration-v0.2-goals.md` 中定义的范围与非目标：

- **目标（v0.2）**
  - **LLM 建议集成**：接入 LLM API（优先支持 DeepSeek），根据当前游戏状态生成建议动作和理由，在 GUI 中实时显示建议，支持点击建议快速发送命令。
  - **游戏知识库构建**：集成结构化游戏数据（卡牌、药水、遗物、状态效果），收集并集成流派策略知识，设计知识加载和查询接口。
  - **种子记录与复现**：在日志中记录每局游戏的随机数种子，支持后续复现和分析。
  - **提示词工程框架**：设计场景化提示词模板（战斗、地图、商店、事件等），实现状态到提示词的转换逻辑，集成游戏知识库内容。
  - **GUI 增强**：将 v0.1 的 LLM 占位区升级为交互式建议面板，添加 LLM 配置对话框，状态栏显示种子信息和 LLM 连接状态。

- **非目标（v0.2）**
  - 不实现全自动游戏循环（仍需要用户点击发送命令）。
  - 不实现复杂的强化学习或蒙特卡洛树搜索算法。
  - 不修改 `CommunicationMod` 代码或协议。
  - 不实现多局游戏的批量测试或统计评估。

### 1.2 关键约束与假设

- **运行环境假设（延续 v0.1）**
  - Slay the Spire + `CommunicationMod` 运行在 **Windows**。
  - Python GUI 进程由 Windows 端的 `CommunicationMod` 启动。
  - Python 最低支持 **3.10+**。

- **协议与输出约束（强约束，必须遵守）**
  - **stdout**：只允许输出协议内容（仅 `ready` 与“命令文本”两类输出）。
  - **stderr**：用于日志与调试输出，避免被 Mod 误当作命令导致协议污染。
  - **LLM API 调用**：通过 HTTP/HTTPS 与外部服务通信，不影响 stdout/stderr 协议。

- **LLM API 约束**
  - 优先支持 DeepSeek API，同时为 OpenAI GPT-4/3.5 或 Anthropic Claude 预留接口。
  - API 调用需考虑速率限制和错误处理。
  - API 密钥等敏感信息需要安全存储（v0.2 使用配置文件明文存储，后续迭代可增强安全性）。

- **知识库数据来源**
  - 游戏数据文件（`cardlist.json`、`potionlist.json`、`reliclist.json`、`powerlist.json`）假设已存在于 `data/` 目录。
  - 流派策略知识从 Wiki 等公开来源提取，存储为结构化 JSON。
  - 知识库缺失项应有适当警告但不导致程序崩溃。

- **性能与响应时间约束**
  - LLM 建议生成期望响应时间在 10 秒内，超时阈值设为 30 秒。
  - 知识库加载应在程序启动时完成，避免运行时阻塞。
  - UI 刷新不应因 LLM 调用而冻结。

### 1.3 术语与约定

- **LLM 建议（LLM Suggestion）**：LLM 根据当前游戏状态生成的建议动作（如 `PLAY Strike 0`）和理由。
- **游戏知识库（Game Knowledge Base）**：包含卡牌、药水、遗物、状态效果、流派策略等结构化游戏数据的集合。
- **知识库条目（Knowledge Entry）**：知识库中的单个数据项，如一张卡牌、一个遗物等。
- **提示词模板（Prompt Template）**：针对不同游戏场景（战斗、地图、商店等）的提示词骨架，包含占位符用于动态填充游戏状态和知识库内容。
- **种子（Seed）**：Slay the Spire 游戏的随机数种子，用于复现相同对局。
- **流派策略（Archetype Strategy）**：针对特定职业（如 Ironclad）的卡组构建和游玩策略，如 Strength Stacking、Exhaust、Block Build 等。
- **场景（Scene）**：游戏中的不同屏幕/阶段类型，如战斗（COMBAT）、地图（MAP）、商店（SHOP）、事件（EVENT）等。

---

## 2. 技术选型（Tech Stack & Rationale）

### 2.1 总体架构扩展

v0.2 在 v0.1 的单进程双线程架构基础上，新增 **LLM 集成层**和**知识库管理层**，整体架构演变为：

- **通信层**（不变）：`transport.py` 负责与 `CommunicationMod` 的 stdin/stdout 协议通信。
- **状态管理层**（不变）：`state_store.py` 负责状态存储与字段提取。
- **UI 层**（增强）：Tkinter GUI，新增 LLM 建议面板、配置对话框、种子显示。
- **LLM 集成层**（新增）：
  - `llm_client.py`：抽象 LLM 客户端接口，实现 DeepSeek 客户端。
  - `prompt_engine.py`：提示词模板管理和渲染引擎。
  - `suggestion_generator.py`：协调状态解析、提示词生成、LLM 调用、结果解析。
- **知识库管理层**（新增）：
  - `knowledge_base.py`：统一知识加载和查询接口。
  - `data/` 目录：存储结构化游戏数据和流派策略知识。
- **配置管理层**（增强）：`config.py` 扩展支持 LLM 配置。

**架构演进考虑**：
- 保持单进程双线程模型，新增模块作为主线程的组件运行。
- LLM 调用使用异步线程或 `concurrent.futures` 避免阻塞 UI。
- 知识库加载在启动时完成，运行时提供同步查询接口（无需额外线程）。

### 2.2 技术栈清单（v0.2 新增）

在 v0.1 技术栈基础上，v0.2 新增以下技术组件：

- **HTTP 客户端**
  - `requests`：用于 LLM API 调用（第三方依赖，需安装）。
  - 或 `httpx`：异步 HTTP 客户端（可选，v0.2 暂不使用异步，保持简单）。
- **配置管理**
  - 沿用 `json` 模块读写配置文件。
  - 敏感信息（API 密钥）明文存储于配置文件（v0.2 简化实现，后续可增强）。
- **数据序列化**
  - 沿用 `json` 模块读写知识库 JSON 文件。
- **异步处理**
  - `concurrent.futures.ThreadPoolExecutor`：用于 LLM 调用的异步执行（避免阻塞 UI）。
- **UI 组件**
  - 沿用 `tkinter`/`ttk`，新增 `ttk.Combobox`、`ttk.Entry`（配置对话框）、`ttk.Button`（建议面板交互）。

> **依赖管理策略**：
> - `requests` 作为唯一新增第三方依赖，通过 `requirements.txt` 管理。
> - 安装命令：`pip install requests`
> - 保持依赖最小化原则，避免引入复杂运行时前置条件。

### 2.3 LLM API 选择与对比

v0.2 优先支持 DeepSeek API，同时为其他提供商预留接口。选择理由：

- **DeepSeek**
  - **优势**：性价比高，支持长上下文，API 文档清晰，对中国开发者友好。
  - **劣势**：英文能力相对 GPT-4 可能稍弱，但足以应对游戏决策任务。
  - **API 端点**：`https://api.deepseek.com/chat/completions`
  - **模型**：
    - `deepseek-chat`（默认）：通用聊天模型，适合一般性建议生成。
    - `deepseek-reasoner`：推理专用模型，适合需要逻辑推理的游戏决策场景。
  - **模型选择**：两个模型均为独立可选项，用户可通过配置文件选择具体使用哪个模型。
  - **成本**：较低，适合频繁调用。

- **OpenAI GPT-4/3.5**
  - **预留接口**：设计抽象 `LLMClient` 基类，便于后续添加 `OpenAIClient`。

- **Anthropic Claude**
  - **预留接口**：同上。

**抽象设计**：
- 定义 `LLMClient` 抽象基类，包含 `generate_suggestion(prompt: str) -> tuple[str, str]` 方法（返回动作和理由）。
- 实现 `DeepSeekClient` 作为第一个具体实现。
- 通过配置选择使用的客户端。

### 2.4 知识库存储格式

知识库采用 JSON 格式存储，目录结构如下：

```
data/
├── cardlist.json      # 卡牌知识
├── potionlist.json    # 药水知识
├── reliclist.json     # 遗物知识
├── powerlist.json     # 状态效果知识
├── archetypes/        # 流派策略知识
│   ├── ironclad.json
│   ├── silent.json
│   └── ...
└── processors/        # 知识库构建脚本（可选）
```

**文件格式示例**（`data/archetypes/ironclad.json`）：

```json
{
  "strength_stack": {
    "description": "Strength Stacking: Focus on cards that increase Strength (like Limit Break) and high-damage attacks.",
    "key_cards": ["Limit Break", "Inflame", "Spot Weakness"],
    "priority": "High damage attacks when strength is accumulated",
    "explaination": "This build focuses on increasing Icon Strength Strength and multiplying its power through the choice of attacks. Attacks that hit multiple creatures, or hit multiple times scale more effectively with Icon Strength Strength. \n Spot Weakness, Flex, Limit Break, Demon Form, and Inflame are cards that offer Icon Strength Strength. \n  A helpful tip with Flex, in particular, is that if you have an Icon Artifact Artifact before you use Flex, or trigger the effect of OrangePellets Orange Pellets after using Flex, you won't lose the Icon Strength Strength gained from it on the next turn. This gives Flex good synergy with sources of Icon Artifact Artifacts, such as ClockworkSouvenir Clockwork Souvenir or Panacea. \n Limit Break also allows you to benefit permanently from temporary strength effects such as Flex. \n Whirlwind/Heavy Blade, Sword Boomerang, Twin Strike, etc. are all cards that synergize well with Icon Strength Strength. \n Reaper becomes a very powerful healing tool with high Icon Strength Strength, especially when paired with a MagicFlower Magic Flower. \n Icon Vulnerable Vulnerability cards such as Bash, Trip, and Thunderclap work very well with the high damaging attacks offered to you with high Icon Strength Strength. \n If Limit Break is upgraded, you can cast it multiple times for exponential strength gain. Headbutt and a small deck size help you cast it more often. Relics and potions that grant some initial strength are very helpful in case you draw Limit Break within the first few turns."
  }
}
```

**设计考虑**：
- JSON 格式易于读写和调试。
- 结构化字段便于程序化查询。
- 支持后续扩展（如添加更多流派或职业）。

### 2.5 提示词模板引擎设计

提示词模板引擎负责根据游戏状态和场景动态生成 LLM 提示词。

**核心组件**：
- `PromptTemplate` 类：表示一个提示词模板，包含模板文本和占位符。
- `PromptEngine` 类：管理多个模板，根据场景选择模板并渲染。

**模板存储方式**：
- 方案 A：硬编码在 `prompt_engine.py` 中（简单，v0.2 采用）。
- 方案 B：存储为外部文件（如 `prompts/` 目录下的 `.txt` 或 `.json` 文件）（灵活，但增加复杂度，v0.2 暂不采用）。

**结论**：v0.2 采用**方案 A（硬编码）**，因为实现简单，能满足 v0.2 的基本需求；方案 B 作为后续迭代的优化方向。

**模板示例**（战斗场景）：

```
第一部分：系统指令与规则（静态，可缓存）
You are an expert Slay the Spire player. Analyze the current game state and suggest the best action.

Command Specifications:
- Available commands are listed in the "Available Commands" section below.
- Command format must be exactly as specified (e.g., PLAY <card_index>, CHOOSE <choice_index>).
- Card indices are 0-based (first card in hand is index 0).
- Choice indices are 1-based (first choice is index 1).
- Potion indices are 0-based (first potion slot is index 0).
- START command format: START <character> <ascension_level> [seed]
- PLAY command format: PLAY <card_index> (0-based index in hand)
- END command: END (end turn)
- CHOOSE command format: CHOOSE <choice_index> (1-based index in choice list)
- POTION command format: POTION <potion_index> (0-based index in potion slots)
- Other commands: PROCEED, RETURN, KEY <key>, CLICK <x> <y>, WAIT, STATE
- Always use the exact command text from available commands.

Output Format:
Please suggest one command from the available commands. Format your response as:
Action: <command>
Reason: <brief reason>

第二部分：游戏上下文（动态，每次变化）
Current State:
- Player: {player_class}, HP: {current_hp}/{max_hp}, Block: {block}
- Energy: {energy}/{max_energy}
- Hand: {hand_cards}
- Draw Pile: {draw_pile_count} cards
- Discard Pile: {discard_pile_count} cards
- Enemies: {enemies}
- Relics: {relics}
- Potions: {potions}

Relevant Game Knowledge:
{relevant_knowledge}

Available Commands: {available_commands}
```

**渲染流程**：
1. 根据 `screen_type` 选择模板（战斗、地图、商店等）。
2. 从游戏状态中提取数据填充占位符。
3. 从知识库查询相关信息（如手牌卡牌效果）填充 `{relevant_knowledge}`。
4. 返回完整提示词字符串。

**性能考虑**：
- 模板渲染应快速，避免复杂计算。
- 可缓存渲染结果（相同状态哈希）避免重复渲染（v0.2 暂不实现，后续可优化）。

### 2.6 UI 增强方案

在 v0.1 GUI 基础上进行以下增强：

- **LLM 建议面板**（替代原占位区）：
  - 显示建议动作和理由。
  - 交互按钮："Use Suggestion"、"Refresh Suggestion"、"Configure LLM..."。
  - 状态指示：生成中、成功、失败、超时。

- **LLM 配置对话框**：
  - API 密钥输入（掩码显示）。
  - 模型选择（DeepSeek 等）。
  - 参数设置（温度、最大 tokens 等）。
  - 测试连接按钮。

- **种子显示区域**：
  - 在 GUI 底部状态栏显示当前游戏种子。
  - 格式：`Seed: 1AS3DF...` 或 `Seed: (not specified)`。

- **知识库状态指示**：
  - 在状态栏或 Logs 面板显示知识库加载状态（已加载 X 张卡牌、Y 个遗物等）。用于确认知识库加载成功，提供加载数据量的反馈，并在加载失败时显示警告。

**UI 布局调整**：
- 原 LLM 占位区升级为交互面板，高度增加以容纳更多内容。
- 配置对话框通过菜单或按钮打开。
- 保持 v0.1 的整体布局不变，避免大幅度重构。

### 2.7 数据流转扩展

#### 2.7.1 外部数据流（新增 LLM API 调用）

在 v0.1 的外部数据流基础上，新增 **LLM API 调用**：

- **Python Client → LLM API**（HTTP/HTTPS）：
  - 发送提示词，接收 JSON 响应。
  - 使用 `requests.post()` 同步调用，或 `ThreadPoolExecutor` 异步调用。
- **LLM API → Python Client**：
  - 返回 JSON 格式的建议动作和理由。

**协议隔离**：
- LLM API 调用通过 HTTP/HTTPS，与 `CommunicationMod` 的 stdin/stdout 协议完全隔离。
- 不会污染 stdout 协议。

#### 2.7.2 内部数据流（新增模块通信）

内部数据流新增以下路径：

- **状态更新 → 建议生成**：
  1. 主线程更新 `latest_state`。
  2. 检查建议生成触发条件（`ready_for_command` 为真等）。
  3. 调用 `suggestion_generator.generate_suggestion(state)`。
  4. `suggestion_generator` 协调 `prompt_engine` 和 `llm_client` 生成建议。
  5. 结果返回给主线程，更新 LLM 建议面板。

- **知识库查询**：
  1. `prompt_engine` 渲染模板时需要查询知识库。
  2. 调用 `knowledge_base.query(card_id)` 等接口。
  3. `knowledge_base` 返回知识条目。

- **种子记录**：
  1. 命令发送时监控 `START` 命令。
  2. 解析种子参数，存储到日志上下文。
  3. 更新 UI 种子显示。

#### 2.7.3 关键数据对象/队列（新增）

- **`suggestion_queue`**（可选）：
  - 用于异步 LLM 调用结果传递。
  - 类型：`queue.Queue`
  - 生产者：LLM 调用线程。
  - 消费者：主线程 `after()` 回调。
  - 用途：避免 LLM 调用阻塞 UI。

- **`knowledge_cache`**：
  - 知识库内存缓存。
  - 类型：`dict` 或专用缓存对象。
  - 在 `knowledge_base.py` 中维护。
  - 用途：加速知识查询，避免重复文件读取。

- **`llm_config`**：
  - LLM 配置数据。
  - 类型：`dict`，从 `config.py` 加载。
  - 包含 API 密钥、模型、参数等。

### 2.8 并发与通信模型扩展

#### 2.8.1 LLM 异步调用线程

为避免 LLM API 调用阻塞 UI，采用以下方案：

- **方案 A：`ThreadPoolExecutor`**（v0.2 采用）
  - 创建 `ThreadPoolExecutor(max_workers=1)` 单线程池。
  - 提交 LLM 调用任务：`executor.submit(llm_client.generate_suggestion, prompt)`。
  - 使用 `Future` 对象跟踪任务状态，主线程定期检查完成状态。
  - 优势：简单，避免手动线程管理。

- **方案 B：专用线程**（v0.1 沿用模式）
  - 创建专用线程处理 LLM 调用。
  - 通过队列传递请求和接收结果。
  - 优势：与现有架构一致，但增加队列管理复杂度。

**结论**：v0.2 采用**方案 A（ThreadPoolExecutor）**。

**选择理由**：
- `ThreadPoolExecutor` 提供更简洁的异步任务管理。
- 适合单次 LLM 调用场景（无需持续运行的线程）。

**超时处理**：
- 设置 `future.result(timeout=30)` 超时。
- 超时后取消任务，在 UI 中显示超时提示。

#### 2.8.2 知识库加载与缓存

- **加载时机**：程序启动时，在 GUI 初始化后、发送 `ready` 前。
- **加载方式**：同步加载，主线程执行。
- **缓存策略**：
  - 全部加载到内存（游戏数据量不大，内存占用可接受）。
  - 使用字典索引加速查询（如按卡牌 ID 索引）。
- **错误处理**：
  - 单个文件加载失败不影响其他文件。
  - 记录警告日志，继续运行。

#### 2.8.3 消息队列扩展

在 v0.1 的 `state_queue` 和 `log_queue` 基础上，可新增：

- **`suggestion_queue`**（可选）：
  - 如果采用专用线程方案，需要此队列传递 LLM 调用结果。
  - 如果采用 `ThreadPoolExecutor` + `Future` 方案，则不需要此队列。

**决策**：v0.2 采用 `ThreadPoolExecutor` + `Future` 方案，不新增 `suggestion_queue`，简化架构。

### 2.9 配置与启动约定扩展

#### 2.9.1 LLM 配置管理

- **配置文件位置**：沿用 v0.1 的配置文件（如 `config.json`），新增 LLM 配置段。
- **配置项示例**：
  ```json
  {
    "llm": {
      "provider": "deepseek",
      "api_key": "sk-...",
      "model": "deepseek-chat",
      "temperature": 0.7,
      "max_tokens": 500,
      "base_url": "https://api.deepseek.com/chat/completions"
    },
    "knowledge_base": {
      "data_dir": "./data"
    }
  }
  ```
- **配置加载**：`config.py` 扩展 `load_config()` 函数，返回包含 LLM 配置的字典。
- **配置持久化**：配置对话框修改后写回配置文件。

#### 2.9.2 知识库路径配置

- **默认路径**：`./data`（相对于脚本所在目录或工作目录）。
- **可配置**：通过配置文件指定 `knowledge_base.data_dir`。
- **路径解析**：优先使用配置路径，不存在时尝试默认路径。

#### 2.9.3 启动顺序调整

v0.2 程序启动顺序调整为：

1. 加载配置
2. （包括 LLM 配置）。
3. 初始化日志系统（同 v0.1）。
4. 加载知识库（`knowledge_base.load_all()`）。
5. 创建队列（`state_queue`, `log_queue`）。
6. 初始化状态存储和命令历史。
7. 创建 GUI。
8. 启动 IO 线程（`StdinReaderThread`）。
9. 启动 `after()` 定时刷新回调。
10. 发送 `ready`。
11. 启动 Tkinter 主循环。

**关键变化**：知识库加载在 GUI 创建前完成，确保后续查询可用。

---

## 3. 系统设计（Architecture）

### 3.1 进程边界与数据流扩展

#### 3.1.1 新增外部服务边界（LLM API）

v0.2 在原有进程边界（Python Client ↔ CommunicationMod）基础上，新增 **Python Client ↔ LLM API** 的外部服务边界：

- **通信协议**：HTTP/HTTPS REST API。
- **认证方式**：Bearer Token（API Key）。
- **数据格式**：JSON 请求与响应。
- **网络要求**：需要互联网连接访问 LLM API 服务。

**边界隔离**：
- LLM API 调用完全独立于 CommunicationMod 协议。
- 即使 LLM API 不可用，不影响与 CommunicationMod 的基本通信（状态接收、命令发送）。
- 错误处理独立：LLM API 调用失败不影响 stdout 协议安全。

#### 3.1.2 数据流方向扩展

**新增数据流路径**：

1. **Python Client → LLM API（请求）**
   - 触发时机：游戏状态更新且满足建议生成条件时。
   - 数据内容：提示词（字符串）。
   - 通道：HTTP POST 请求。

2. **LLM API → Python Client（响应）**
   - 数据内容：JSON 格式的建议动作和理由。
   - 通道：HTTP 响应。

3. **知识库加载路径**（启动时）：
   - 文件系统 → Python Client：读取 JSON 文件到内存缓存。

4. **种子记录路径**：
   - `START` 命令解析 → 日志文件 + UI 显示。

**数据流时序图**（LLM 建议生成）：

```mermaid
sequenceDiagram
    participant CM as CommunicationMod
    participant IO as IO Thread
    participant Main as Main Thread
    participant LLM as LLM API
    participant KB as Knowledge Base

    Note over CM,Main: 状态更新触发
    CM->>IO: stdin: 状态 JSON
    IO->>Main: 投递到 state_queue
    Main->>Main: 检查触发条件
    Main->>KB: 查询相关游戏知识
    KB->>Main: 返回知识条目
    Main->>Main: 渲染提示词模板
    Main->>LLM: HTTP POST 提示词
    Note over LLM: 生成建议
    LLM->>Main: JSON 响应（动作+理由）
    Main->>Main: 解析响应，更新 UI
    Main->>Main: 显示建议（等待用户点击）

    opt 用户使用建议
        Main->>CM: stdout: 建议动作命令
    end
```

#### 3.1.3 关键时序（LLM 建议生成）

1. **触发条件**：
   - `ready_for_command` 为 `true`。
   - 游戏状态发生变化（`last_state_ts` 更新）。
   - 非错误状态（`error` 字段不存在或为空）。
   - 可选：距离上次生成建议超过最小间隔（如 5 秒，避免频繁调用）。

2. **生成流程**：
   - 根据 `screen_type` 选择提示词模板。
   - 从游戏状态提取必要信息。
   - 查询知识库获取相关卡牌/遗物/效果描述。
   - 渲染完整提示词。
   - 异步调用 LLM API。
   - 解析响应，提取动作和理由。
   - 更新 UI 显示建议。

3. **取消与重试**：
   - 如果状态在 LLM 调用期间再次更新，可取消当前调用（若未完成）并重新生成。
   - 实现方式：检查 `future` 状态，若未完成则 `future.cancel()`。

### 3.2 模块划分（v0.2 新增）

#### 3.2.1 新增模块列表

在 v0.1 模块基础上，v0.2 新增以下模块：

1. **`llm_client.py`**
   - **职责**：抽象 LLM 客户端接口，实现具体提供商客户端。
   - **主要类**：
     - `LLMClient`（抽象基类）：定义 `generate_suggestion(prompt)` 接口。
     - `DeepSeekClient`：DeepSeek API 实现。
     - `OpenAIClient`（预留）：OpenAI API 实现（v0.2 不实现）。
     - `AnthropicClient`（预留）：Anthropic Claude API 实现（v0.2 不实现）。

2. **`prompt_engine.py`**
   - **职责**：管理提示词模板，根据游戏状态渲染提示词。
   - **主要类**：
     - `PromptTemplate`：模板类，包含模板文本和占位符映射。
     - `PromptEngine`：引擎类，管理模板集合，提供渲染方法。

3. **`suggestion_generator.py`**
   - **职责**：协调状态解析、提示词生成、LLM 调用、结果解析。
   - **主要类**：
     - `SuggestionGenerator`：生成器类，依赖 `PromptEngine` 和 `LLMClient`。

4. **`knowledge_base.py`**
   - **职责**：统一知识加载、缓存和查询接口。
   - **主要类**：
     - `KnowledgeBase`：知识库类，管理所有知识条目。
     - `KnowledgeEntry`（可选）：知识条目基类。

5. **`ui/llm_panel.py`**
   - **职责**：LLM 建议交互面板 UI 组件。
   - **主要类**：
     - `LLMPanel`：面板类，显示建议和按钮。

6. **`ui/config_dialog.py`**
   - **职责**：LLM 配置对话框 UI 组件。
   - **主要类**：
     - `ConfigDialog`：对话框类，配置 LLM 参数。

7. **`config.py`（扩展）**
   - **职责**：扩展配置管理，支持 LLM 配置。

#### 3.2.2 模块依赖关系

```
main.py
  ├── logging_config.py
  ├── config.py (扩展) ←───────────┐
  ├── knowledge_base.py ←───────────┼── data/ 目录
  ├── transport.py
  ├── state_store.py
  ├── command_history.py
  ├── llm_client.py ───────────────┐
  ├── prompt_engine.py ────────────┼─┐
  ├── suggestion_generator.py ←────┘ │
  └── ui/                            │
      ├── main_window.py             │
      │   ├── ui/state_view.py       │
      │   ├── ui/command_input.py    │
      │   ├── ui/logs_panel.py       │
      │   ├── ui/command_reference.py│
      │   ├── ui/llm_panel.py ←──────┘
      │   └── ui/config_dialog.py ←──┐
      └── ...                        │
                                     │
config.json (配置文件) ───────────────┘
```

**依赖方向**：
- `suggestion_generator` 依赖 `prompt_engine` 和 `llm_client`。
- `prompt_engine` 依赖 `knowledge_base` 查询游戏知识。
- `ui/llm_panel` 依赖 `suggestion_generator` 触发建议生成。
- `ui/config_dialog` 依赖 `config.py` 读写配置。
- 所有模块通过主线程协调，避免循环依赖。

#### 3.2.3 模块间通信

- **同步调用**（主线程内）：
  - `suggestion_generator.generate_suggestion(state)` → `prompt_engine.render()` → `knowledge_base.query()`。
  - UI 事件 → `llm_panel.on_use_suggestion()` → `transport.send_command()`。

- **异步调用**（跨线程）：
  - `suggestion_generator` → `ThreadPoolExecutor` → `llm_client.generate_suggestion()`（HTTP 调用）。
  - 结果通过 `Future` 对象返回主线程。

- **配置读写**：
  - `config_dialog` ↔ `config.py` ↔ `config.json` 文件。

- **状态传递**：
  - 沿用 v0.1 的队列机制：`state_queue` 传递游戏状态。

### 3.3 关键时序（Handshake / Loop 扩展）

#### 3.3.1 LLM 建议生成时序

**详细步骤**：

1. **状态接收**（同 v0.1）：
   - IO 线程从 stdin 读取状态 JSON。
   - 投递到 `state_queue`（投递前清空，只保留最新）。

2. **主线程消费状态**：
   - `after()` 回调从 `state_queue` 消费最新状态。
   - 更新 `latest_state`。
   - 更新 UI（State JSON Tab、分类视图、顶部状态栏）。

3. **检查建议生成条件**：
   - 检查 `ready_for_command == true`。
   - 检查 `in_game == true`（可选）。
   - 检查 `screen_type` 是否支持（战斗、地图、商店等）。
   - 检查距离上次生成时间间隔（避免频繁调用）。

4. **触发建议生成**：
   - 调用 `suggestion_generator.generate_suggestion_async(state)`。
   - 该方法内部：
     a. 同步渲染提示词（调用 `prompt_engine`）。
     b. 提交 LLM 调用任务到 `ThreadPoolExecutor`。
     c. 返回 `Future` 对象。

5. **监控任务状态**：
   - 主线程保存 `future` 引用。
   - 在后续 `after()` 回调中检查 `future.done()`。
   - 若完成，获取结果，更新 LLM 建议面板。
   - 若超时（>30 秒），取消任务，显示超时提示。

6. **用户交互**：
   - 用户点击 "Use Suggestion"，发送建议动作到 stdout。
   - 用户点击 "Refresh Suggestion"，重新生成建议（取消当前任务，重新执行步骤 4）。

#### 3.3.2 知识库加载时序

1. **程序启动**：
   - `main.py` 调用 `knowledge_base.load_all()`。
   - 遍历 `data/` 目录，加载所有 JSON 文件。
   - 构建内存缓存和索引。

2. **错误处理**：
   - 单个文件加载失败：记录警告，跳过该文件。
   - 目录不存在：记录错误，知识库为空（后续查询返回空）。

3. **运行时查询**：
   - `prompt_engine` 渲染时调用 `knowledge_base.query_card(card_id)` 等。
   - 同步返回知识条目（内存缓存，快速）。

#### 3.3.3 种子记录时序

1. **命令发送监控**：
   - 在 `transport.send_command()` 或命令历史记录处监控 `START` 命令。
   - 解析命令格式：`START <PlayerClass> [AscensionLevel] [Seed]`。

2. **种子提取**：
   - 正则表达式或字符串分割提取种子部分。
   - 种子格式：通常为英数字符串（如 `1AS3DF`）。

3. **记录与显示**：
   - 存储到日志上下文（`logging` 额外字段）。
   - 写入日志文件（每条日志包含种子信息）。
   - 更新 UI 底部状态栏显示种子。

4. **缺失处理**：
   - 如果 `START` 命令未提供种子，显示 "Seed: (not specified)"。

### 3.4 状态刷新与性能策略扩展

v0.2 在 v0.1 的性能策略基础上，新增 LLM 建议生成、知识库查询等特性，需要扩展相应的性能策略。整体目标仍是“可用且不冻结”，同时考虑 LLM API 调用成本与响应延迟。

#### 3.4.1 LLM 建议生成触发条件

为避免频繁调用 LLM API 造成成本过高或响应延迟影响体验，v0.2 实现以下触发条件：

- **基本条件**（必须全部满足）：
  - `ready_for_command == true`（可发送命令状态）。
  - `in_game == true`（游戏中状态）。
  - `screen_type` 属于支持场景（战斗、地图、商店等，配置可调）。
  - 当前状态不包含 `error` 字段。

- **节流条件**（避免频繁调用）：
  - **最小间隔**：距离上次成功生成建议至少 5 秒（可配置）。
  - **状态变化**：游戏状态发生显著变化（如手牌更新、敌人行动、血量变化等）。
  - **用户手动触发**：用户点击“Refresh Suggestion”按钮可立即生成新建议，不受时间间隔限制。

- **取消与覆盖**：
  - 如果 LLM 调用过程中状态再次更新（用户操作或游戏变化），检查当前 `Future` 状态。
  - 若任务未完成（`future.running()`），可调用 `future.cancel()` 取消当前调用，重新发起新请求。
  - 避免生成过时建议，确保建议基于最新游戏状态。

#### 3.4.2 建议缓存与节流策略

- **建议缓存**（v0.2 暂不实现，预留设计）：
  - 可缓存键：游戏状态哈希（排除时间戳等变化字段）+ 当前场景。
  - 缓存值：LLM 建议（动作 + 理由）。
  - 缓存有效期：5 秒或直到状态变化。
  - **优点**：减少重复 LLM 调用，降低成本与延迟。
  - **缺点**：增加实现复杂度，需谨慎处理状态哈希计算。

- **API 调用节流**：
  - **单线程池**：使用 `ThreadPoolExecutor(max_workers=1)` 确保同一时间只有一个 LLM 调用。
  - **超时控制**：设置 `future.result(timeout=30)`，超时后取消任务。
  - **错误退避**：连续调用失败时，逐步增加重试间隔（1秒、5秒、30秒）。

- **UI 反馈**：
  - 建议生成中：显示“Generating suggestion...”和进度指示。
  - 建议就绪：显示建议内容和理由。
  - 生成失败：显示“Failed to generate suggestion. Click to retry.”。

#### 3.4.3 知识库查询性能优化

知识库在启动时加载到内存，运行时查询为内存操作，性能开销小，但仍需优化：

- **内存缓存策略**：
  - **全量加载**：启动时将所有 JSON 文件加载到内存字典。
  - **索引构建**：按卡牌 ID、遗物 ID、效果 ID 等构建哈希索引，实现 O(1) 查询。
  - **惰性加载**（v0.2 不采用）：仅当查询时加载对应文件（增加复杂度，v0.2 不采用）。

- **查询优化**：
  - **批量查询**：当需要查询多个卡牌信息时，批量执行（如渲染提示词时查询手牌所有卡牌）。
  - **结果缓存**：在同一状态周期内缓存查询结果（如本次渲染中已查询的卡牌不再重复查询）。

- **内存监控**：
  - 知识库数据量预估：卡牌 ~200 条、遗物 ~100 条、药水 ~20 条、效果 ~100 条，总内存占用 < 10MB。
  - 若后续数据增长，可考虑分片加载或压缩存储（v0.2 暂不需要）。

#### 3.4.4 状态刷新与 UI 渲染优化（继承 v0.1）

v0.2 继承 v0.1 的状态刷新策略，并针对新增组件优化：

- **`after()` 刷新频率**：保持 100ms，平衡响应性与性能。
- **批量消费日志**：每次最多 10 条，避免 UI 冻结。
- **状态只保留最新**：`state_queue` 只保留最新一条状态。
- **LLM 面板渲染**：
  - 建议更新使用局部更新（`label.config(text=...)`），避免全量重绘。
  - 状态指示（生成中/成功/失败）使用图标或颜色变化，视觉反馈清晰。

### 3.5 错误处理策略扩展

v0.2 在 v0.1 错误处理策略基础上，新增 LLM 集成与知识库相关的错误场景。整体目标仍是“不崩溃、可观测、可恢复”，确保用户体验与系统稳定性。

#### 3.5.1 LLM API 调用失败

- **场景**：调用 DeepSeek API 失败，无法生成 LLM 建议。
- **可能原因**：
  - 网络连接问题（超时、连接拒绝）。
  - API 密钥无效或过期。
  - 超出速率限制或配额。
  - 服务端错误（5xx）。
  - 请求格式错误（如提示词过长）。

- **处理策略**：
  1. **重试机制**：
     - 首次失败：立即重试 1 次（可能为瞬时网络问题）。
     - 二次失败：等待 5 秒后重试。
     - 三次失败：等待 30 秒后重试，并标记为“服务不可用”。
  2. **错误分类与反馈**：
     - **网络错误**（超时、连接拒绝）：提示“网络连接失败，请检查网络”。
     - **认证错误**（401/403）：提示“API 密钥无效，请检查配置”。
     - **配额错误**（429）：提示“API 调用频率超限，请稍后重试”。
     - **服务错误**（5xx）：提示“服务暂时不可用，请稍后重试”。
     - **请求错误**（4xx）：记录错误详情，提示“请求格式错误”。
  3. **降级处理**：
     - LLM 建议面板显示“建议生成失败”和具体错误信息。
     - “Use Suggestion”按钮禁用，避免用户点击无效建议。
     - 保留手动命令输入功能，不影响基本游戏操作。

- **恢复**：
  - 网络恢复后自动重试（通过“Refresh Suggestion”按钮或定时检测）。
  - 用户可修改配置（API 密钥、模型参数）后重试。
  - 若持续失败，LLM 功能降级为仅显示错误状态，不影响其他功能。

#### 3.5.2 知识库加载失败

- **场景**：启动时加载知识库文件失败。
- **可能原因**：
  - `data/` 目录不存在或路径错误。
  - 单个 JSON 文件格式错误或编码问题。
  - 文件权限不足（只读、无访问权限）。
  - 磁盘空间不足。

- **处理策略**：
  1. **分级加载**：
     - 尝试加载每个文件，独立捕获异常。
     - 单个文件失败不影响其他文件加载。
     - 记录加载失败的文件名和错误原因。
  2. **降级运行**：
     - 部分知识库加载失败：程序继续运行，缺失知识的部分查询返回空。
     - 全部知识库加载失败：程序仍可运行，但 LLM 建议中不包含游戏知识。
  3. **用户反馈**：
     - 在状态栏显示知识库加载状态（如“知识库：3/4 文件加载成功”）。
     - 在 Logs 面板记录详细错误信息。
     - 若关键文件缺失（如 `cardlist.json`），显示警告提示。

- **恢复**：
  - 修复文件路径、权限或文件内容后，需要重启程序重新加载。
  - v0.2 不支持运行时重新加载知识库（后续迭代可考虑）。

#### 3.5.3 提示词模板渲染失败

- **场景**：渲染提示词模板时发生错误。
- **可能原因**：
  - 模板占位符缺失对应的游戏状态数据。
  - 游戏状态数据结构不符合预期（字段类型错误）。
  - 知识库查询失败导致 `{relevant_knowledge}` 渲染异常。
  - 模板语法错误（硬编码错误）。

- **处理策略**：
  1. **防御性编程**：
     - 使用 `.get()` 方法安全访问状态字典字段。
     - 为所有占位符提供默认值（如 `{field|default}`）。
     - 验证知识库查询结果，处理 `None` 返回值。
  2. **错误捕获**：
     - 在 `prompt_engine.render()` 中捕获所有异常。
     - 记录错误日志，包含当前状态摘要和异常详情。
  3. **降级输出**：
     - 若渲染失败，返回简化提示词（仅包含基本状态和命令）。
     - 或在 UI 中显示“无法生成建议，请手动操作”。

- **恢复**：
  - 通常为代码逻辑错误，需要修复模板或状态提取逻辑。
  - 程序可继续运行，但 LLM 建议质量可能下降。

#### 3.5.4 种子解析失败

- **场景**：从 `START` 命令中解析种子参数失败。
- **可能原因**：
  - `START` 命令格式不符合预期（缺少参数、多余空格）。
  - 种子参数格式异常（包含非法字符）。
  - 命令监控逻辑错误（未正确捕获 `START` 命令）。

- **处理策略**：
  1. **宽松解析**：
     - 使用正则表达式匹配 `START\s+(\w+)\s+(\d+)\s*(\w*)?`。
     - 若种子部分为空或无效，标记为“未指定种子”。
     - 记录原始命令文本便于调试。
  2. **错误处理**：
     - 解析失败不影响命令发送（命令仍发送给游戏）。
     - 在日志中记录解析失败警告。
     - UI 显示“Seed: (parse error)”或“Seed: (not specified)”。
  3. **用户反馈**：
     - 在 Logs 面板显示种子解析结果。
     - 若种子记录成功，在状态栏显示“Seed: XXXXXX”。

- **恢复**：
  - 种子解析失败不影响游戏进行，仅影响记录功能。
  - 用户可手动记录种子（通过查看日志或游戏界面）。

#### 3.5.5 继承 v0.1 的错误处理

v0.2 继续沿用 v0.1 的所有错误处理策略：

- **JSON 解析失败**：记录错误日志，丢弃无效行，继续读取。
- **stdin EOF**：检测连接断开，更新 UI 状态，保持程序运行。
- **状态中的 `error` 字段**：在 GUI 中明显展示错误信息。
- **协议污染防护**：严格约束 stdout 输出，确保只输出协议内容。
- **日志文件创建失败**：降级到仅使用 stderr 和 GUI Logs 面板。
- **GUI 初始化失败**：捕获异常，记录错误日志，程序退出。

---

## 4. UI 设计（对应 v0.2 原型）

v0.2 在 v0.1 GUI 基础上进行增强，将 LLM 占位区升级为交互式建议面板，新增配置对话框，并在状态栏增加种子和知识库状态显示。v0.1 的原有组件（左侧分类区域、右侧 Tabs、命令输入、命令历史、Logs 面板）保持不变。

### 4.1 顶部状态栏增强

v0.2 的顶部状态栏在 v0.1 基础上新增 LLM 连接状态和知识库状态显示，同时保持原有字段。

- **新增字段**：
  - **LLM Connection**：显示 LLM API 连接状态，取值：
    - `CONNECTED`：成功连接 DeepSeek API，可正常调用。
    - `DISCONNECTED`：API 连接失败或未配置。
    - `CONFIGURED`：已配置 API 密钥但未测试连接。
    - `ERROR`：最近一次调用失败。
  - **Knowledge Base**：显示知识库加载状态，取值：
    - `LOADED (X/Y)`：成功加载 X 个文件中的 Y 个（如 `LOADED (3/4)`）。
    - `MISSING`：`data/` 目录不存在或全部文件加载失败。
    - `PARTIAL`：部分文件加载失败。

- **继承 v0.1 字段**（展示规则不变）：
  - **Connection**：与 CommunicationMod 的连接状态。
  - **Handshake**：`ready` 握手状态。
  - **ready_for_command**：可发送命令状态。
  - **in_game**：游戏中状态。
  - **screen_type**：当前屏幕类型。
  - **last_state_ts**：最近状态更新时间。

- **布局优化**：
  - 使用 `ttk.Frame` 容器，内部使用 `ttk.Label` 网格布局。
  - 新增字段与原有字段使用分隔符（`|`）或不同颜色区分。
  - LLM Connection 状态使用颜色编码：
    - 绿色：`CONNECTED`
    - 黄色：`CONFIGURED`
    - 红色：`DISCONNECTED`/`ERROR`
  - Knowledge Base 状态：
    - 绿色：`LOADED (4/4)`（全部加载成功）
    - 黄色：`LOADED (3/4)`（部分加载成功）
    - 红色：`MISSING`（全部加载失败）

- **更新策略**：
  - LLM Connection：每次 API 调用成功/失败时更新。
  - Knowledge Base：程序启动时加载完成后更新。
  - 其他字段：继承 v0.1 的更新策略（状态更新时刷新）。

### 4.2 LLM 建议交互面板

LLM 建议交互面板替代 v0.1 的 LLM 占位区，提供实时建议生成、显示和交互功能。

#### 4.2.1 建议展示区域

- **位置与布局**：位于 GUI 底部（Command Input/History 下方），独立面板，高度可调节。
- **内容结构**：
  ```
  ┌─────────────────────────────────────────────────────────────────────────┐
  │ Suggested action: PLAY Strike 0                                          │
  │ Reason: Enemy has low HP, prioritize damage to eliminate threat.        │
  └─────────────────────────────────────────────────────────────────────────┘
  ```
- **实现细节**：
  - **动作显示**：使用 `ttk.Label` 或 `tk.Text`（只读），字体稍大或加粗突出。
  - **理由显示**：使用 `tk.Text`（只读，多行，自动换行），支持滚动（若理由较长）。
  - **样式设计**：
    - 背景色与主界面区分（浅灰色或主题色）。
    - 边框或分隔线明确划分区域。
    - 动作与理由使用不同颜色或字体权重区分。

- **更新机制**：
  - 主线程调用 `llm_panel.update_suggestion(action: str, reason: str)` 更新内容。
  - 使用局部更新（`label.config(text=...)`、`text.delete()/insert()`），避免全量重绘。
  - 若建议为空（未生成），显示提示文本："Click 'Refresh Suggestion' to generate advice."

#### 4.2.2 交互按钮

- **按钮布局**：位于建议展示区域下方，水平排列。
- **按钮列表**：
  1. **Use Suggestion**：
     - **功能**：将当前建议的动作发送到游戏（调用 `transport.send_command()`）。
     - **状态**：建议就绪时启用，无建议或生成中时禁用。
     - **反馈**：点击后按钮短暂变为"Sent!"，1秒后恢复；命令追加到历史列表。
  2. **Refresh Suggestion**：
     - **功能**：立即触发新的 LLM 建议生成（忽略时间间隔限制）。
     - **状态**：始终启用（除非 LLM 服务不可用）。
     - **反馈**：点击后显示"Generating..."，直到建议生成完成。
  3. **Configure LLM...**：
     - **功能**：打开 LLM 配置对话框（见 4.3）。
     - **状态**：始终启用。

- **实现细节**：
  - 使用 `ttk.Button`，统一样式和尺寸。
  - 按钮间距均匀，使用 `ttk.Frame` 和 `pack(side=tk.LEFT, padx=5)` 布局。
  - 按钮工具提示（`ttk.Tooltip` 或简单 label）说明功能。

- **状态联动**：
  - 当 LLM API 调用失败时，"Use Suggestion" 和 "Refresh Suggestion" 按钮禁用。
  - 建议生成中时，"Refresh Suggestion" 显示为"Generating..."并禁用。
  - 配置无效（无 API 密钥）时，按钮显示为灰色并提示"Configure API first"。

#### 4.2.3 状态指示

- **位置**：建议展示区域右上角或按钮旁边。
- **指示类型**：
  1. **生成状态**：
     - ⏳ **Generating**：LLM 建议生成中（显示旋转图标或进度条）。
     - ✅ **Ready**：建议就绪，可点击使用。
     - ❌ **Failed**：生成失败（显示错误图标）。
     - ⏰ **Timeout**：生成超时（30秒）。
  2. **发送状态**：
     - ✅ **Sent**：建议已发送到游戏。
     - 🔄 **Sending**：发送中（瞬时状态，通常不显示）。

- **实现方式**：
  - 使用 `ttk.Label` 配合图标字符（Unicode）或小图标。
  - 或使用 Canvas 绘制简单图形（圆点 + 颜色）。
  - 状态文本辅助说明（如"Generating... (5s)"）。

- **颜色编码**：
  - 绿色：✅ Ready / ✅ Sent
  - 蓝色：⏳ Generating
  - 黄色：⏰ Timeout
  - 红色：❌ Failed
  - 灰色：Disabled / Inactive

- **更新时机**：
  - 状态变化时立即更新（生成开始、完成、失败、超时）。
  - 与按钮状态同步更新。

### 4.3 LLM 配置对话框

LLM 配置对话框提供 API 配置界面，支持 DeepSeek 及其他未来提供商。

#### 4.3.1 配置项设计

- **对话框类型**：模态对话框（`tk.Toplevel` + `grab_set()`）。
- **打开方式**：点击 "Configure LLM..." 按钮或菜单项。
- **布局结构**：垂直表单布局，使用 `ttk.LabelFrame` 分组。

- **配置字段**：
  1. **Provider**（提供商）：
     - 类型：`ttk.Combobox`（下拉选择）。
     - 选项：`["DeepSeek", "OpenAI (预留)", "Anthropic (预留)"]`。
     - 默认：`"DeepSeek"`。
  2. **API Key**：
     - 类型：`ttk.Entry`（`show="*"` 掩码显示）。
     - 提示文本："Enter your DeepSeek API key"。
     - 验证：输入时实时检查格式（`sk-` 开头）。
  3. **Model**（模型）：
     - 类型：`ttk.Combobox`（依赖 Provider 选择）。
     - DeepSeek 选项：`["deepseek-chat", "deepseek-reasoner"]`。
     - 默认：`"deepseek-chat"`。
  4. **Parameters**（参数）：
     - **Temperature**：`ttk.Scale`（0.0-2.0） + `ttk.Label` 显示数值。
     - **Max Tokens**：`ttk.Entry`（数字输入，默认 500）。
     - **Base URL**：`ttk.Entry`（可选，默认 DeepSeek 端点）。
  5. **Test Connection**（测试连接）：
     - 按钮：`ttk.Button`，点击后发送测试请求验证 API 密钥。
     - 结果：显示 "Success" 或错误信息。

- **按钮区域**（对话框底部）：
  - **Save**：保存配置并关闭对话框。
  - **Test & Save**：测试连接，成功则保存。
  - **Cancel**：取消更改，关闭对话框。
  - **Reset to Defaults**：恢复默认配置。

- **输入验证**：
  - API Key 非空验证。
  - Model 选项有效性验证。
  - Temperature 范围验证（0.0-2.0）。
  - Max Tokens 数值验证（>0）。

#### 4.3.2 配置持久化

- **存储位置**：沿用 v0.1 的配置文件（如 `config.json`），新增 `llm` 配置段。
- **配置结构**：
  ```json
  {
    "llm": {
      "provider": "deepseek",
      "api_key": "sk-...",
      "model": "deepseek-chat",
      "temperature": 0.7,
      "max_tokens": 500,
      "base_url": "https://api.deepseek.com/chat/completions"
    },
    "knowledge_base": {
      "data_dir": "./data"
    }
  }
  ```
- **加载时机**：程序启动时，在 GUI 初始化前。
- **保存时机**：
  - 用户点击 "Save" 或 "Test & Save" 按钮。
  - 使用 `json.dump()` 写回文件，保持缩进格式。
- **安全考虑**（v0.2 简化）：
  - API 密钥明文存储于配置文件。
  - 后续迭代可考虑加密存储或环境变量。
- **配置回滚**：
  - 若新配置导致连接失败，自动回滚到上次有效配置。
  - 在日志中记录配置变更历史。

### 4.4 种子显示区域

- **位置**：GUI 底部状态栏最右侧，或单独一行。
- **显示格式**：
  - `Seed: 1AS3DF`（种子存在）。
  - `Seed: (not specified)`（种子未指定）。
  - `Seed: (parse error)`（种子解析失败）。
- **实现细节**：
  - 使用 `ttk.Label`，字体稍小或灰色。
  - 点击种子可复制到剪贴板（可选功能）。
  - 鼠标悬停显示完整种子（若被截断）。
- **更新时机**：
  - 用户发送 `START` 命令后立即更新。
  - 种子解析失败时显示错误状态。
  - 游戏重置或新局时清除种子显示。

### 4.5 知识库状态指示

- **位置**：顶部状态栏的 "Knowledge Base" 字段（见 4.1）。
- **详细视图**（可选）：点击状态字段可展开详细面板，显示：
  - 已加载文件列表及状态（✅/❌）。
  - 各类型数据统计：卡牌 X 张、遗物 Y 个、药水 Z 瓶等。
  - 加载错误详情（文件名 + 错误原因）。
- **实现细节**：
  - 状态栏显示摘要信息。
  - 详细面板使用 `ttk.Treeview` 展示文件列表。
  - 错误信息可复制，便于调试。
- **更新时机**：
  - 程序启动时加载完成后更新。
  - 仅启动时加载一次，运行时不再更新（v0.2 设计）。

---

## 5. 任务拆解（Milestones / Task Breakdown）

<!-- TODO: 详细内容待补充 -->

### 5.1 拆解原则

v0.2 的任务拆解遵循与 v0.1 一致的原则，确保开发过程可控、可迭代、可测试，同时针对 LLM 集成与知识库构建的特点进行调整：

- **小步可交付**：每个任务应尽可能小，代码变动控制在合理范围内（例如单个任务不超过 200-300 行代码），每个任务完成后都能得到一个可运行、可测试的中间版本。
- **任务有顺序**：任务按依赖关系排序，基础任务（例如知识库加载、配置管理）在前，依赖任务（例如 LLM 建议生成、UI 增强）在后；后续任务可以依赖前序任务的交付物。
- **允许重复工作**：后续任务在开发过程中，允许对前序任务的实现进行修改、重构或优化（例如任务 A 实现了知识库基础结构，任务 B 在添加流派策略时可能调整知识库查询接口）。
- **验收明确**：每个任务都有明确的验收点，便于判断任务是否完成。
- **LLM 相关任务的特殊考虑**：
  - LLM API 集成任务需要设计降级处理，确保 API 不可用时不影响基础功能。
  - 知识库构建任务需要考虑数据来源的可靠性和格式兼容性。
  - UI 增强任务需要保持与 v0.1 的兼容性，避免破坏已有功能。

### 5.2 任务概览表（按顺序）

> 说明：表格为概述；每个任务的详细说明见 5.3。

| Task ID | 任务名称 | 对应 User Story（2.x） | 主要交付物 | 验收点（简述） |
|---|---|---|---|---|
| T1 | 知识库模块设计与实现 | User Story 4（游戏知识库集成） | `knowledge_base.py` + `data/` 目录结构 | 能正确加载游戏数据文件，提供查询接口 |
| T2 | LLM 客户端基础 | User Story 1（LLM 实时建议生成） | `llm_client.py`（含 `LLMClient` 抽象基类与 `DeepSeekClient` 实现） | 能成功连接 DeepSeek API 并返回有效响应 |
| T3 | 提示词模板引擎 | User Story 7（场景化提示词） | `prompt_engine.py`（含 `PromptTemplate` 与 `PromptEngine` 类） | 能根据游戏状态和场景渲染完整提示词 |
| T4 | 建议生成器 | User Story 1（LLM 实时建议生成） | `suggestion_generator.py` | 能协调状态解析、提示词生成、LLM 调用和结果解析 |
| T5 | 种子记录机制 | User Story 6（游戏种子记录） | `command_history.py` 或 `transport.py` 扩展 | 能从 `START` 命令解析种子并记录到日志和 UI |
| T6 | LLM 建议面板 UI | User Story 1（LLM 实时建议生成）<br>User Story 2（点击建议快速执行） | `ui/llm_panel.py` | 能显示建议动作和理由，提供交互按钮 |
| T7 | LLM 配置对话框 UI | User Story 3（LLM 配置与管理） | `ui/config_dialog.py` | 能配置 API 密钥、模型、参数，支持测试连接 |
| T8 | 主入口整合与测试 | 所有 User Stories（整合） | `main.py` 扩展 + 各模块集成 | 程序能正常启动，所有功能集成工作 |

### 5.3 逐任务详细说明

#### T1：知识库模块设计与实现

- **目标**：设计并实现游戏知识库模块，提供结构化游戏数据的加载、缓存和查询接口。
- **对应 User Story**：User Story 4（游戏知识库集成）
- **实现要点**：
  - 创建 `knowledge_base.py` 模块，实现 `KnowledgeBase` 类。
  - 设计知识库数据模型：卡牌、药水、遗物、状态效果、流派策略等。
  - 实现 `load_all()` 方法：启动时遍历 `data/` 目录，加载所有 JSON 文件。
  - 实现内存缓存和索引构建（按 ID 哈希索引），提供 `query_card(card_id)`、`query_relic(relic_id)` 等查询接口。
  - 支持错误处理：单个文件加载失败不影响其他文件，记录警告日志。
  - 设计 `data/` 目录结构（见 2.4 节），提供示例文件。
- **涉及模块/文件**：`knowledge_base.py`、`data/` 目录下的 JSON 文件
- **验收方法**：
  - 单元测试：创建测试知识库文件，验证加载和查询功能。
  - 手动测试：启动程序，验证知识库能正确加载 `data/` 目录下的文件。
  - 验证查询接口能返回正确的知识条目。
- **风险/注意事项**：
  - 知识库文件格式必须符合预期，否则加载失败。
  - 需要考虑文件编码（UTF-8）和 JSON 格式正确性。
  - 内存缓存策略需权衡内存占用与查询性能（游戏数据量不大，全量加载可接受）。

#### T2：LLM 客户端基础

- **目标**：实现 LLM 客户端抽象接口，并提供 DeepSeek API 的具体实现。
- **对应 User Story**：User Story 1（LLM 实时建议生成）
- **实现要点**：
  - 创建 `llm_client.py` 模块，定义 `LLMClient` 抽象基类，包含 `generate_suggestion(prompt: str) -> tuple[str, str]` 方法（返回动作和理由）。
  - 实现 `DeepSeekClient` 类，继承 `LLMClient`，使用 `requests` 库调用 DeepSeek API。
  - 支持配置参数：API 密钥、模型（`deepseek-chat` 或 `deepseek-reasoner`）、温度、最大 tokens、base URL。
  - 实现错误处理：网络超时（30秒）、认证失败、速率限制等，返回适当的错误信息。
  - 预留 `OpenAIClient` 和 `AnthropicClient` 接口（v0.2 不实现，仅留空类或占位）。
  - 设计客户端工厂函数，根据配置创建对应的客户端实例。
- **涉及模块/文件**：`llm_client.py`、`config.py`（读取 LLM 配置）、`requirements.txt`（新增 `requests` 依赖）
- **验收方法**：
  - 单元测试：使用模拟响应测试客户端逻辑。
  - 手动测试：配置有效 API 密钥，发送测试提示词，验证能获得有效响应。
  - 验证错误处理：模拟网络故障、无效密钥等场景，确保程序不崩溃。
- **风险/注意事项**：
  - API 密钥需要安全存储（v0.2 使用配置文件明文存储）。
  - 需要处理 API 调用频率限制，避免过快调用。
  - 确保 HTTP 请求超时设置合理（30秒），避免阻塞 UI。

#### T3：提示词模板引擎

- **目标**：实现提示词模板引擎，根据游戏场景和状态动态生成 LLM 提示词，优化 DeepSeek KV 缓存使用。
- **对应 User Story**：User Story 7（场景化提示词）
- **实现要点**：
  - 创建 `prompt_engine.py` 模块，实现 `PromptTemplate` 和 `PromptEngine` 类。
  - 采用硬编码模板方案（v0.2 简化实现），在代码中定义至少 3 类场景的模板：战斗（COMBAT）、地图（MAP）、商店（SHOP）。
  - 模板设计遵循 DeepSeek KV 缓存优化原则：将静态指令部分（Command Specifications）置于模板前部，动态状态部分置于后部。
  - 实现 `render(scene_type: str, state: dict, knowledge: dict) -> str` 方法，根据场景选择模板，填充状态数据和知识库内容。
  - 状态数据提取：从游戏状态中提取玩家信息、手牌、敌人、遗物等字段。
  - 知识库集成：查询知识库获取相关卡牌/遗物/效果描述，填充到 `{relevant_knowledge}` 占位符。
  - 支持模板占位符的默认值处理，避免因字段缺失导致渲染失败。
- **涉及模块/文件**：`prompt_engine.py`、`knowledge_base.py`（查询知识）、`state_store.py`（状态提取）
- **验收方法**：
  - 单元测试：创建测试状态和知识，验证模板渲染正确。
  - 手动测试：在不同游戏场景下，验证生成的提示词包含正确的状态信息和知识库引用。
  - 验证模板结构符合 KV 缓存优化要求（静态部分在前）。
- **风险/注意事项**：
  - 模板渲染性能需关注，避免复杂计算影响响应速度。
  - 需要处理状态字段缺失的情况，提供合理的默认值。
  - 模板内容需要精心设计，确保 LLM 能理解并生成符合格式的响应。

#### T4：建议生成器

- **目标**：实现建议生成器，协调状态解析、提示词生成、LLM 异步调用和结果解析的全流程。
- **对应 User Story**：User Story 1（LLM 实时建议生成）
- **实现要点**：
  - 创建 `suggestion_generator.py` 模块，实现 `SuggestionGenerator` 类。
  - 依赖注入：接收 `prompt_engine` 和 `llm_client` 实例。
  - 实现 `generate_suggestion_async(state: dict) -> concurrent.futures.Future` 方法：
    - 同步渲染提示词（调用 `prompt_engine.render()`）。
    - 使用 `ThreadPoolExecutor(max_workers=1)` 提交 LLM 调用任务。
    - 返回 `Future` 对象供主线程监控状态。
  - 实现建议生成触发条件检查（见 3.4.1 节）：`ready_for_command == true`、`in_game == true`、场景支持、时间间隔等。
  - 实现结果解析：从 LLM 响应中提取动作和理由，验证格式（`Action: <command>\nReason: <reason>`）。
  - 支持任务取消：状态更新时检查当前 `Future`，若未完成则 `future.cancel()`。
- **涉及模块/文件**：`suggestion_generator.py`、`prompt_engine.py`、`llm_client.py`、`state_store.py`、`concurrent.futures`
- **验收方法**：
  - 集成测试：模拟完整流程，从状态输入到建议输出。
  - 验证异步调用：确保 UI 不被阻塞。
  - 验证触发条件：在满足/不满足条件时分别测试。
  - 验证错误处理：LLM 调用失败时返回适当错误信息。
- **风险/注意事项**：
  - 异步调用需要正确处理线程池的生命周期。
  - 需要确保 `Future` 对象在主线程中正确监控和清理。
  - 结果解析需要容错，处理 LLM 响应格式不一致的情况。

#### T5：种子记录机制

- **Important**: 这个功能被标记为 won't do，因为优先级不高。
- **目标**：实现游戏种子记录机制，从 `START` 命令中解析种子参数并记录到日志和 UI。
- **对应 User Story**：User Story 6（游戏种子记录）
- **实现要点**：
  - 在命令发送监控点（`transport.send_command()` 或 `command_history.py`）捕获 `START` 命令。
  - 使用正则表达式解析命令格式：`START\\s+(\\w+)\\s+(\\d+)\\s*(\\w*)?`，提取种子部分（第三个参数）。
  - 种子存储：将种子信息存储到日志上下文（`logging` 额外字段），并在每条日志中附带种子信息。
  - UI 更新：在 GUI 底部状态栏显示种子信息（格式：`Seed: XXXXXX` 或 `Seed: (not specified)`）。
  - 错误处理：种子解析失败时记录警告，但不影响命令发送。
  - 种子重置：游戏重置或新局时清除种子显示。
- **涉及模块/文件**：`transport.py` 或 `command_history.py`（命令监控）、`logging_config.py`（日志上下文）、`ui/main_window.py`（状态栏显示）
- **验收方法**：
  - 手动测试：发送带种子的 `START` 命令（如 `START IRONCLAD 0 1AS3DF`），验证种子被正确解析和显示。
  - 验证日志文件：检查日志中是否包含种子信息。
  - 验证异常情况：发送不带种子的 `START` 命令，验证显示 `Seed: (not specified)`。
- **风险/注意事项**：
  - 种子解析依赖命令格式的稳定性，若格式变化可能导致解析失败。
  - 需要处理用户通过其他方式开始游戏（不通过 GUI）的情况，此时种子无法记录。

#### T6：LLM 建议面板 UI

- **目标**：实现 LLM 建议交互面板 UI，替代 v0.1 的 LLM 占位区，提供建议显示和交互功能。
- **对应 User Story**：User Story 1（LLM 实时建议生成）、User Story 2（点击建议快速执行）
- **实现要点**：
  - 创建 `ui/llm_panel.py` 模块，实现 `LLMPanel` 类（继承 `ttk.Frame`）。
  - 面板布局：
    - 建议展示区域：使用 `ttk.Label`（动作）和 `tk.Text`（理由，只读，多行，自动换行）。
    - 交互按钮区域：水平排列三个按钮："Use Suggestion"、"Refresh Suggestion"、"Configure LLM..."。
    - 状态指示：右上角使用 `ttk.Label` 配合图标字符显示生成状态。
  - 实现 `update_suggestion(action: str, reason: str)` 方法：更新建议内容。
  - 实现按钮回调：
    - "Use Suggestion"：调用 `transport.send_command()` 发送建议动作。需要和键盘快捷键 u 绑定，可以实现按 u 就实现按钮点击的功能
    - "Refresh Suggestion"：触发新的建议生成（调用 `suggestion_generator`）。需要和键盘快捷键 r 绑定，可以实现按 r 就实现按钮点击的功能
    - "Configure LLM..."：打开配置对话框（见 T7）。需要和键盘快捷键 c 绑定，可以实现按 c 就实现按钮点击的功能。
  - 状态联动：根据 LLM 服务状态启用/禁用按钮，提供视觉反馈。
  - 样式设计：背景色与主界面区分，动作与理由使用不同字体权重。
- **涉及模块/文件**：`ui/llm_panel.py`、`ui/main_window.py`（整合面板）、`suggestion_generator.py`（触发建议生成）、`transport.py`（发送命令）
- **验收方法**：
  - 手动测试：验证面板能正确显示建议动作和理由。
  - 交互测试：点击 "Use Suggestion" 验证命令发送；点击 "Refresh Suggestion" 验证重新生成建议。
  - 状态测试：模拟 LLM 生成中、成功、失败等状态，验证 UI 反馈正确。
- **风险/注意事项**：
  - 需要确保 UI 更新在主线程中进行（通过队列或 `after()` 回调）。
  - 按钮状态需要与 LLM 服务状态同步，避免用户点击无效按钮。
  - 面板高度需合理设计，避免占用过多空间。

#### T7：LLM 配置对话框 UI

- **目标**：实现 LLM 配置对话框，提供 API 配置界面，支持 DeepSeek 及其他未来提供商。
- **对应 User Story**：User Story 3（LLM 配置与管理）
- **实现要点**：
  - 创建 `ui/config_dialog.py` 模块，实现 `ConfigDialog` 类（继承 `tk.Toplevel`）。
  - 对话框设计：
    - 模态对话框（`grab_set()`），通过 "Configure LLM..." 按钮打开。
    - 垂直表单布局，使用 `ttk.LabelFrame` 分组：Provider、API Key、Model、Parameters。
    - 配置字段：
      - Provider：`ttk.Combobox`（选项：DeepSeek、OpenAI（预留）、Anthropic（预留））。
      - API Key：`ttk.Entry`（`show="*"` 掩码显示），实时格式验证（`sk-` 开头）。
      - Model：`ttk.Combobox`（依赖 Provider 选择，DeepSeek 选项：`deepseek-chat`、`deepseek-reasoner`）。
      - Parameters：Temperature（`ttk.Scale` + 数值标签）、Max Tokens（`ttk.Entry`）、Base URL（`ttk.Entry`）。
    - 按钮区域：Save、Test & Save、Cancel、Reset to Defaults。
  - 功能实现：
    - 从 `config.py` 加载当前配置填充表单。
    - 输入验证：API Key 非空、Model 有效性、Temperature 范围（0.0-2.0）。
    - 测试连接按钮：发送测试请求验证 API 密钥有效性。
    - 配置保存：将表单数据写回 `config.py`，持久化到 `config.json`。
- **涉及模块/文件**：`ui/config_dialog.py`、`config.py`（读写配置）、`llm_client.py`（测试连接）
- **验收方法**：
  - 手动测试：打开配置对话框，验证所有字段正确显示和交互。
  - 配置保存：修改配置并保存，验证能持久化到文件。
  - 测试连接：使用有效/无效 API 密钥测试连接功能。
  - 输入验证：测试各种无效输入，验证验证机制工作。
- **风险/注意事项**：
  - API 密钥明文显示问题：使用掩码显示，但内存中仍是明文。
  - 配置对话框需正确处理打开/关闭，避免多个实例。
  - 测试连接需要异步执行，避免阻塞 UI。


#### T8：主入口整合与测试

- **目标**：整合所有 v0.2 新增模块，扩展主入口程序，实现完整功能集成与测试。
- **对应 User Story**：所有 User Stories（整合）
- **实现要点**：
  - 扩展 `main.py`：调整启动顺序，集成 v0.2 新增模块。
  - 启动顺序调整（见 2.9.3 节）：
    1. 加载配置（包括 LLM 配置）。
    2. 初始化日志系统。
    3. 加载知识库（`knowledge_base.load_all()`）。
    4. 创建队列（`state_queue`, `log_queue`）。
    5. 初始化状态存储和命令历史。
    6. 创建 GUI（集成新增 UI 组件）。
    7. 启动 IO 线程（`StdinReaderThread`）。
    8. 启动 `after()` 定时刷新回调。
    9. 发送 `ready`。
    10. 启动 Tkinter 主循环。
  - 模块集成：
    - 创建 `suggestion_generator` 实例（依赖 `prompt_engine` 和 `llm_client`）。
    - 将 `LLMPanel` 集成到主窗口布局。
    - 连接按钮事件到相应处理函数。
    - 在 `after()` 回调中集成建议生成触发逻辑。
  - 测试策略：
    - 编写集成测试用例，覆盖关键流程。
    - 提供模拟测试模式，可在无真实游戏环境下测试 LLM 功能。
    - 确保 v0.1 原有功能不受影响（回归测试）。
- **涉及模块/文件**：`main.py`（主入口）、所有 v0.2 新增模块
- **验收方法**：
  - 端到端测试：由 CommunicationMod 启动程序，验证完整 v0.2 功能。
  - 集成测试：验证所有模块正确协作，LLM 建议能正常生成和显示。
  - 回归测试：验证 v0.1 原有功能（状态接收、命令发送、日志等）仍正常工作。
  - 性能测试：验证 LLM 调用不影响 UI 响应性。
- **风险/注意事项**：
  - 集成复杂度高，需要仔细测试各模块接口。
  - 需要确保向后兼容，v0.1 用户升级后能平滑过渡。
  - 错误处理需要覆盖所有新增模块的异常情况。

---

## 6. 验收与测试计划（对齐 Definition of Done）

本验收测试计划基于 `iteration-v0.2-goals.md` 中定义的 **Definition of Done**，确保 v0.2 新增功能的质量与稳定性。每个验收项对应一个 DoD，包含验收标准、测试方法和验收通过条件。

### 6.1 LLM 配置与连接验证（对应 DoD 1）

**验收标准**：
- GUI 提供 DeepSeek API 配置界面，支持 API 密钥、温度等参数配置。
- 程序能成功连接 DeepSeek API 并返回有效响应。
- 架构为其他提供商（OpenAI、Anthropic）预留接口。

**测试方法**：
1. **配置界面测试**：
   - 打开 LLM 配置对话框，验证所有配置字段可见且可编辑。
   - 验证 Provider 下拉框包含 DeepSeek、OpenAI（预留）、Anthropic（预留）选项。
   - 验证 API Key 输入框支持掩码显示（`show="*"`）。
   - 验证 Model 选择框根据 Provider 动态更新（DeepSeek 显示 `deepseek-chat` 和 `deepseek-reasoner`）。
2. **连接测试**：
   - 输入有效的 DeepSeek API 密钥，点击 "Test Connection" 按钮。
   - 验证连接成功，显示 "Success" 或类似提示。
   - 使用无效密钥测试，验证显示适当的错误信息（如 "Invalid API key"）。
3. **配置持久化测试**：
   - 修改配置并保存，关闭程序后重启。
   - 验证配置能正确加载并应用。

**验收通过条件**：
- ✅ 配置界面所有功能正常工作。
- ✅ 能成功连接 DeepSeek API 并获得有效响应。
- ✅ 配置能正确持久化。
- ✅ 错误处理适当，程序不崩溃。

### 6.2 实时建议生成验证（对应 DoD 2）

**验收标准**：
- 当游戏状态更新且 `ready_for_command` 为真时，自动触发 LLM 建议生成。
- 建议包含具体动作（如 `PLAY Strike 0`）和简要理由。
- 建议在 GUI 中正确显示，期望响应时间在 10 秒内，超时阈值设为 30 秒。

**测试方法**：
1. **触发条件测试**：
   - 模拟不同游戏状态（战斗、地图、商店），验证仅当 `ready_for_command == true` 且 `in_game == true` 时触发建议生成。
   - 验证场景支持：战斗、地图、商店场景触发，其他场景（如主菜单）不触发。
   - 验证时间间隔：连续状态更新时，确保最小间隔（如 5 秒）生效。
2. **建议质量测试**：
   - 验证生成的建议包含 `Action: <command>` 和 `Reason: <reason>` 格式。
   - 验证动作格式符合命令规范（如 `PLAY 0`、`CHOOSE 1` 等）。
   - 验证理由内容合理，与当前游戏状态相关。
3. **性能测试**：
   - 使用秒表或程序计时，验证建议生成响应时间在 10 秒内（理想情况）。
   - 模拟网络延迟，验证超时机制（30 秒）正常工作，UI 显示超时提示。

**验收通过条件**：
- ✅ 建议生成触发条件正确。
- ✅ 建议格式正确，包含动作和理由。
- ✅ 响应时间可接受（≤30 秒），超时处理适当。
- ✅ 建议在 GUI 中正确显示。

### 6.3 建议交互执行验证（对应 DoD 3）

**验收标准**：
- 点击 "Use Suggestion" 按钮可将建议动作发送到游戏。
- 发送后建议状态更新（如显示 "Sent!"），避免重复发送，并显示发送的时间。
- 如果 LLM 生成建议超时（>30 秒），在建议区域显示超时提示，并允许用户手动刷新。

**测试方法**：
1. **发送功能测试**：
   - 生成有效建议后，点击 "Use Suggestion" 按钮。
   - 验证命令被发送到 stdout（可通过重定向捕获验证）。
   - 验证命令历史记录更新，包含发送时间戳。
2. **状态更新测试**：
   - 发送后验证按钮状态变化（如禁用或显示 "Sent!"）。
   - 验证建议区域显示发送状态指示（如 ✅ Sent）。
   - 验证短时间内重复点击 "Use Suggestion" 不会重复发送同一命令。
3. **超时处理测试**：
   - 模拟 LLM 调用超时（>30 秒），验证建议区域显示超时提示（如 "Timeout after 30s"）。
   - 验证 "Refresh Suggestion" 按钮在超时后可用，点击可重新生成建议。
4. **刷新功能测试**：
   - 点击 "Refresh Suggestion" 按钮，验证取消当前生成任务（若存在）并启动新的生成。
   - 验证刷新不受时间间隔限制（可立即触发）。

**验收通过条件**：
- ✅ 建议能正确发送到游戏。
- ✅ 发送后 UI 状态更新适当。
- ✅ 超时处理正确，用户可手动刷新。
- ✅ 刷新功能正常工作。

### 6.4 游戏知识库集成验证（对应 DoD 4）

**验收标准**：
- 程序启动时加载 `data/` 目录下的知识库文件（`cardlist.json`、`potionlist.json`、`reliclist.json`、`powerlist.json`）。
- LLM 提示词中包含相关游戏知识的引用（如当前手牌的卡牌效果描述）。
- 知识库缺失项有适当警告但不导致程序崩溃。

**测试方法**：
1. **知识库加载测试**：
   - 启动程序，验证控制台或日志显示知识库加载状态（如 "Loaded 4/4 knowledge files"）。
   - 验证 `data/` 目录下的 JSON 文件被正确解析。
   - 模拟文件缺失或格式错误，验证程序继续运行并记录警告日志。
2. **提示词集成测试**：
   - 在战斗场景中，手牌包含已知卡牌（如 "Strike"）。
   - 捕获生成的提示词，验证包含该卡牌的效果描述（从知识库查询）。
   - 验证 `{relevant_knowledge}` 占位符被正确填充。
3. **缺失处理测试**：
   - 使用未知卡牌 ID 测试，验证查询返回空或默认值，不导致渲染失败。
   - 移除 `data/` 目录或关键文件，验证程序降级运行（LLM 建议中无知识库内容）。
4. **UI 状态显示测试**：
   - 验证顶部状态栏的 "Knowledge Base" 字段显示加载状态（如 "LOADED (4/4)"）。
   - 点击状态字段（若支持）查看详细加载信息。

**验收通过条件**：
- ✅ 知识库能正确加载和查询。
- ✅ 提示词中包含相关知识引用。
- ✅ 知识库缺失时降级运行，程序不崩溃。
- ✅ 加载状态在 UI 中可见。

### 6.5 流派策略支持验证（对应 DoD 5）

**验收标准**：
- 为 Ironclad 职业集成至少 2 种常见流派策略知识（从 Wiki 等来源提取），作为可选参考。
- GUI 提供开关控制是否在提示词中包含流派策略知识，用户可自由开启/关闭此功能。

**测试方法**：
1. **流派知识加载测试**：
   - 验证 `data/archetypes/ironclad.json` 文件被正确加载。
   - 验证至少包含 2 种流派策略（如 "strength_stack"、"exhaust"）。
   - 验证流派知识数据结构正确（包含 description、key_cards、priority 等字段）。
2. **提示词集成测试**：
   - 当流派策略开关开启时，验证提示词中包含相关流派知识引用。
   - 当开关关闭时，验证提示词中不包含流派知识。
   - 验证流派知识被适当格式化插入到提示词中。
3. **UI 开关测试**：
   - 验证 GUI 中存在流派策略开关控件（如复选框或按钮）。
   - 验证开关状态能持久化保存（程序重启后保持上次状态）。
   - 验证开关状态变化即时生效（无需重启）。
4. **相关性测试**：
   - 当玩家职业为 Ironclad 时，验证流派知识被引用。
   - 当玩家职业为其他（如 Silent）时，验证不引用 Ironclad 流派知识（或引用对应职业知识，若存在）。

**验收通过条件**：
- ✅ 流派策略知识正确加载和查询。
- ✅ 提示词能根据开关状态包含或不包含流派知识。
- ✅ UI 开关控件工作正常，状态持久化。
- ✅ 流派知识引用与职业相关。

### 6.6 种子记录验证（对应 DoD 6）

**验收标准**：
- 当用户通过 GUI 输入 `START` 命令时，程序自动解析命令中的种子参数（如果提供）。
- 种子信息被记录到日志文件中，并在 GUI 底部显示（如 `Seed: XXXXXX`）。
- 如果 `START` 命令未提供种子参数，显示 `Seed: (not specified)`。

**测试方法**：
1. **种子解析测试**：
   - 通过 GUI 发送 `START IRONCLAD 0 1AS3DF` 命令。
   - 验证种子 "1AS3DF" 被正确解析。
   - 验证 GUI 底部状态栏显示 `Seed: 1AS3DF`。
2. **日志记录测试**：
   - 检查日志文件，验证种子信息被记录到日志上下文。
   - 验证后续日志条目都附带种子信息。
   - 验证日志格式包含种子字段（如 `[Seed: 1AS3DF]` 前缀）。
3. **缺失种子测试**：
   - 发送 `START IRONCLAD 0`（无种子参数）。
   - 验证 GUI 显示 `Seed: (not specified)`。
   - 验证日志中记录种子为未指定状态。
4. **种子重置测试**：
   - 发送带种子的 `START` 命令后，再发送其他命令或游戏重置。
   - 验证种子显示在适当时候被清除或重置。
5. **格式容错测试**：
   - 发送格式异常的 `START` 命令（如多余空格、错误参数顺序）。
   - 验证程序不崩溃，种子解析尽力而为，失败时记录警告。

**验收通过条件**：
- ✅ 种子能正确解析和显示。
- ✅ 种子信息被记录到日志文件。
- ✅ 缺失种子时显示适当提示。
- ✅ 解析失败时程序不崩溃。

### 6.7 场景化提示词验证（对应 DoD 7）

**验收标准**：
- 实现至少 3 类场景的提示词模板（战斗、地图、商店）。
- 提示词能根据游戏状态动态填充相关信息。

**测试方法**：
1. **模板覆盖测试**：
   - 验证 `prompt_engine.py` 中定义了至少 3 个场景模板：COMBAT、MAP、SHOP。
   - 验证每个模板针对场景特点优化（如战斗模板强调手牌和敌人，地图模板强调路径选择）。
   - 验证模板结构符合 DeepSeek KV 缓存优化要求（静态指令在前，动态状态在后）。
2. **动态填充测试**：
   - 在不同场景下捕获生成的提示词。
   - 验证提示词中包含当前场景特有的状态信息：
     - 战斗：玩家血量、能量、手牌、敌人状态。
     - 地图：当前节点、可用路径、精英/商店/休息室位置。
     - 商店：可用卡牌、遗物、药水、金币数量。
   - 验证占位符被正确替换，无残留 `{placeholder}` 文本。
3. **知识库集成测试**：
   - 验证每个场景的提示词都包含 `{relevant_knowledge}` 部分。
   - 验证知识库查询结果被正确插入到提示词中。
4. **错误处理测试**：
   - 模拟状态字段缺失，验证模板渲染使用默认值而不崩溃。
   - 验证未知场景类型使用默认模板或降级处理。

**验收通过条件**：
- ✅ 至少 3 类场景模板实现。
- ✅ 提示词能根据状态动态填充。
- ✅ 模板结构符合 KV 缓存优化。
- ✅ 错误处理健壮。

### 6.8 错误处理验证（对应 DoD 8）

**验收标准**：
- LLM API 调用失败时在 GUI 中显示具体错误信息（如网络连接失败、API 密钥无效、服务不可用等），帮助用户诊断。
- 程序不会因为 LLM 调用失败而崩溃，但会保持错误状态直到问题解决。
- 所有 LLM 调用都有适当的超时和重试机制。

**测试方法**：
1. **错误分类测试**：
   - 模拟各种错误场景，验证 GUI 显示相应的错误信息：
     - 网络错误（断开网络）：显示 "Network connection failed"。
     - 认证错误（无效 API 密钥）：显示 "Invalid API key"。
     - 配额错误（速率限制）：显示 "API rate limit exceeded"。
     - 服务错误（5xx）：显示 "Service temporarily unavailable"。
   - 验证错误信息具体、可操作，帮助用户诊断问题。
2. **程序健壮性测试**：
   - 在 LLM 调用过程中强制终止程序，验证无资源泄漏。
   - 连续触发多个错误场景，验证程序不崩溃，保持运行状态。
   - 验证错误状态下，其他功能（状态接收、命令发送）仍正常工作。
3. **超时与重试测试**：
   - 模拟网络超时（>30 秒），验证调用被取消，UI 显示超时提示。
   - 验证重试机制：首次失败立即重试，后续失败增加间隔。
   - 验证重试次数有限制（如最多 3 次），避免无限重试。
4. **降级处理测试**：
   - 当 LLM 服务不可用时，验证 "Use Suggestion" 和 "Refresh Suggestion" 按钮被禁用。
   - 验证手动命令输入功能仍可用。
   - 验证错误恢复：修复问题后（如恢复网络），LLM 功能能自动或手动恢复。

**验收通过条件**：
- ✅ 错误信息具体且对用户有帮助。
- ✅ 程序在错误状态下不崩溃，其他功能正常。
- ✅ 超时和重试机制工作正常。
- ✅ 降级处理适当，基础功能不受影响。

### 6.9 回归清单（防协议污染 / UI 不冻结 / 性能）

**关键回归测试**（确保 v0.1 核心功能不被破坏，v0.2 新增功能满足性能要求）：

1. **协议污染防护**（继承 v0.1）：
   - ✅ 验证所有日志都输出到 stderr，stdout 只包含 `ready` 和命令文本。
   - ✅ 验证 LLM API 调用通过 HTTP/HTTPS，不影响 stdout 协议。
   - ✅ 验证异常栈不会输出到 stdout。
   - ✅ 验证调试信息不会输出到 stdout。

2. **UI 不冻结**（增强 v0.2）：
   - ✅ 验证 LLM 异步调用不阻塞 UI 主线程。
   - ✅ 验证接收大量状态更新时，UI 仍响应（`after()` 刷新机制有效）。
   - ✅ 验证 LLM 调用过程中，用户仍可进行其他操作（如手动输入命令）。
   - ✅ 验证知识库加载在启动时完成，不阻塞 UI 初始化。

3. **性能要求**（v0.2 新增）：
   - ✅ 验证 LLM 建议生成响应时间 ≤30 秒（超时阈值）。
   - ✅ 验证提示词渲染快速（≤1 秒），不成为性能瓶颈。
   - ✅ 验证知识库查询快速（内存缓存，≤100ms）。
   - ✅ 验证建议生成触发条件检查轻量，不增加显著开销。

4. **线程安全**（继承并扩展 v0.1）：
   - ✅ 验证所有 Tk 组件操作都在主线程中进行。
   - ✅ 验证 LLM 异步调用通过 `ThreadPoolExecutor` 和 `Future` 安全协调。
   - ✅ 验证队列（`state_queue`、`log_queue`）正确传递数据，无竞争条件。

5. **错误处理回归**（继承 v0.1）：
   - ✅ 验证 JSON 解析失败时程序不崩溃，继续运行。
   - ✅ 验证 stdin EOF 时程序能优雅处理。
   - ✅ 验证日志文件创建失败时程序仍能运行（降级到仅 stderr）。

6. **向后兼容**（v0.2 重要）：
   - ✅ 验证 v0.1 用户升级后，原有配置仍能加载（无 `llm` 字段时使用默认值）。
   - ✅ 验证 v0.1 所有功能（状态接收、命令发送、日志等）仍正常工作。
   - ✅ 验证新增 UI 组件不影响原有布局和功能。

**验收通过条件**：
- ✅ 所有回归测试项通过。
- ✅ v0.1 核心功能完整保留。
- ✅ v0.2 新增功能满足性能要求。

---

## 7. 风险与开放问题（Risks / Open Questions）

v0.2 在 v0.1 的基础上新增 LLM 集成与知识库构建，引入了新的风险面，同时继承了 v0.1 的部分风险。本章节分析 v0.2 特有的风险与应对策略，并列出待决问题。

### 7.1 风险与应对

#### 7.1.1 API 成本与控制

- **风险描述**：频繁调用 LLM API（尤其是 DeepSeek）可能产生高额费用。若未实现请求频率控制，用户可能因意外频繁调用导致成本超支。
- **应对策略**：
  - **请求节流**：实现建议生成触发条件检查（见 3.4.1 节），确保仅在 `ready_for_command == true` 且游戏状态发生显著变化时触发调用，避免无效调用。
  - **最小间隔限制**：设置最小调用间隔（默认 5 秒），避免连续状态更新导致频繁调用。
  - **用户可控**：提供“Refresh Suggestion”按钮供用户手动触发，但不自动频繁调用。
  - **成本监控提示**：在 GUI 或日志中提示 API 调用次数，提醒用户关注成本。
- **缓解程度**：通过节流与触发条件可显著降低调用频率，但无法完全消除成本；用户需自行控制使用频率。

#### 7.1.2 响应延迟影响体验

- **风险描述**：LLM 生成建议可能需要数秒（期望 ≤10 秒，超时阈值 30 秒），期间用户可能已手动操作，导致建议过时或与用户操作冲突。
- **应对策略**：
  - **异步调用**：使用 `ThreadPoolExecutor` 进行异步 LLM 调用，避免阻塞 UI。
  - **状态变化检测**：在 LLM 调用过程中，若游戏状态再次更新，检查当前 `Future` 状态，若未完成则 `future.cancel()` 取消当前调用，重新基于最新状态生成建议。
  - **超时处理**：设置 30 秒超时，超时后取消任务，在 UI 中显示超时提示。
  - **UI 反馈**：在建议生成期间显示“Generating...”状态，提醒用户等待。
- **缓解程度**：异步调用保证 UI 不冻结；状态变化检测避免生成过时建议；但仍无法完全消除延迟带来的体验影响。

#### 7.1.3 知识库完整性与更新

- **风险描述**：游戏知识库（卡牌、遗物、药水、效果、流派策略）可能不完整或过时，影响 LLM 建议质量。若知识库缺失关键信息，LLM 可能基于不完整知识做出错误决策。
- **应对策略**：
  - **分级加载**：启动时尝试加载所有知识库文件，单个文件失败不影响其他文件加载。
  - **缺失降级**：查询知识库时，若未找到对应条目，返回空或默认值，不导致程序崩溃。
  - **加载状态反馈**：在 GUI 顶部状态栏显示知识库加载状态（如“LOADED (4/5)”），提示用户加载情况。
  - **后续更新机制**：v0.2 不实现运行时更新，但预留知识库文件结构，后续可通过替换文件更新。
- **缓解程度**：程序能降级运行（无知识库仍可生成建议，但质量可能下降）；加载状态反馈帮助用户识别问题。

#### 7.1.4 提示词工程复杂性

- **风险描述**：设计有效的提示词模板需要多次迭代和测试，占用较多开发时间；若提示词设计不当，LLM 可能无法生成符合格式的响应或做出不合理建议。
- **应对策略**：
  - **模板模块化**：将提示词分为静态指令部分（Command Specifications）和动态状态部分，便于单独调试和优化。
  - **KV 缓存优化**：按 DeepSeek KV 缓存优化原则，将静态指令置于模板前部，动态状态置于后部，提升性能。
  - **多场景模板**：针对不同游戏场景（战斗、地图、商店）设计专用模板，提高针对性。
  - **格式校验**：在 `suggestion_generator` 中解析 LLM 响应时，校验 `Action:` 和 `Reason:` 格式，若格式不符则视为失败。
- **缓解程度**：通过模板模块化和格式校验可降低错误率，但仍需实际游戏测试迭代优化。

#### 7.1.5 种子获取可靠性

- **风险描述**：种子记录依赖于用户通过 GUI 输入 `START` 命令时包含种子参数。如果用户不提供种子或通过其他方式开始游戏（如直接游戏内开始），种子将无法记录，影响后续复现与分析。
- **应对策略**：
  - **命令解析**：在 `transport.send_command()` 或命令历史记录处监控 `START` 命令，使用正则表达式解析种子参数。
  - **宽松解析**：若 `START` 命令格式异常或种子参数缺失，标记为“未指定种子”，不导致解析失败。
  - **日志记录**：无论是否成功解析种子，均在日志中记录解析结果，便于调试。
  - **UI 反馈**：在 GUI 底部状态栏显示种子信息（或“未指定”）。
- **缓解程度**：种子记录依赖于用户行为，无法强制获取；但解析失败不影响命令发送和游戏进行。

#### 7.1.6 跨平台配置管理

- **风险描述**：API 密钥等敏感信息需要安全存储。v0.2 采用配置文件明文存储，存在安全风险；若未来支持跨平台（Windows/Linux/macOS），配置路径与安全策略可能更复杂。
- **应对策略**：
  - **v0.2 简化实现**：在配置文件（`config.json`）的 `llm` 字段中明文存储 API 密钥，提供基础功能。
  - **输入掩码**：在配置对话框中，API 密钥输入框使用 `show="*"` 掩码显示，避免旁观者直接看到密钥。
  - **预留接口**：设计 `config.py` 抽象配置读写接口，便于后续替换为加密存储或环境变量。
  - **路径处理**：配置文件路径使用 `pathlib` 处理，兼容不同平台路径分隔符。
- **缓解程度**：v0.2 以满足功能为主，安全性较低；后续迭代可增强加密存储。

#### 7.1.7 继承 v0.1 的风险（部分缓解）

v0.2 继续面临 v0.1 的以下风险，应对策略基本保持不变：

- **外部进程启动配置不确定**：CommunicationMod 启动命令配置问题（应对：明确推荐启动命令格式，提供排障指南）。
- **stdin/stdout 混杂输出（协议污染）**：LLM API 调用通过 HTTP/HTTPS，不影响 stdout 协议；继续严格约束 stdout 只输出 `ready` 和命令文本。
- **JSON 体量与刷新频率**：沿用 v0.1 的节流策略（`after(100ms)`，只保留最新状态）。
- **索引与命令语义易误用**：Command Reference Tab 提供命令语法参考；LLM 建议可能生成错误索引，需用户审核。
- **日志文件创建失败**：降级到仅 stderr 和 GUI Logs 面板。
- **GUI 初始化失败**：捕获 `tk.TclError`，记录错误日志退出。

### 7.2 待决问题（v0.2 暂不处理，后续迭代考虑）

以下问题在 v0.2 中暂不处理，可作为后续迭代的优化方向：

1. **性能优化策略**
   - **缓存常见状态建议**：是否缓存游戏状态哈希对应的 LLM 建议，减少重复 API 调用？
   - **异步调用与 UI 刷新协调**：当前使用 `ThreadPoolExecutor` + `Future`，是否需要更复杂的背压控制？
   - **v0.2 决策**：暂不实现缓存，保持简单；根据实际性能表现再优化。

2. **配置安全增强**
   - **API 密钥加密存储**：是否需要对配置文件中的 API 密钥进行加密？
   - **环境变量支持**：是否支持通过环境变量传递 API 密钥，避免配置文件明文存储？
   - **v0.2 决策**：暂不实现，使用配置文件明文存储；后续迭代根据安全需求增强。

3. **知识库运行时更新**
   - **热重载支持**：是否支持运行时重新加载知识库文件，无需重启程序？
   - **自动更新机制**：是否从在线源自动获取最新游戏数据？
   - **v0.2 决策**：暂不实现，知识库在启动时加载一次；后续迭代可考虑热重载。

4. **LLM 响应格式强化**
   - **结构化输出**：是否要求 LLM 输出 JSON 等结构化格式，便于程序解析？
   - **多轮对话**：是否支持多轮对话上下文，提升建议连贯性？
   - **v0.2 决策**：使用简单文本格式（`Action:` / `Reason:`），满足 v0.2 需求。

5. **种子获取方式增强**
   - **游戏内自动获取**：是否尝试从游戏状态中自动提取种子，不依赖 `START` 命令解析？
   - **种子历史管理**：是否提供种子历史列表和快速复用功能？
   - **v0.2 决策**：仅从 `START` 命令参数解析，满足基本记录需求。

6. **继承 v0.1 的未确认问题**
   - 命令输入验证、日志文件管理、无头模式支持、跨平台支持等问题继承自 v0.1，v0.2 暂不处理。

---

**文档状态**：已完成
**下一步**：文档编写完成，请用户审阅整体内容。