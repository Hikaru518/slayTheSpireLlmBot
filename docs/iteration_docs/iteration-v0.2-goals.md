# Iteration v0.2 - LLM 智能建议与游戏知识库集成

- **版本号**：v0.2
- **文档完成时间**：2025-12-16

## 0. 背景与范围（Scope / Non-goals）

### 背景

- v0.1 已实现与 `CommunicationMod` 的通信闭环和调试 GUI，为 LLM 集成奠定了基础。
- 本迭代目标：在 v0.1 的稳定通信和可视化基础上，接入 LLM 提供智能游戏建议，并构建游戏知识库，为后续自动化决策做准备。

### 本迭代范围（Scope）

- **LLM 建议集成**：
  - 接入 LLM API（优先支持 DeepSeek，同时为 OpenAI GPT-4/3.5 或 Anthropic Claude 预留接口），根据当前游戏状态生成建议动作和理由。
  - 在 GUI 的 LLM 建议占位区实时显示建议，支持点击建议快速发送命令。
  - 保留手动输入命令能力，形成"LLM建议 + 人工修正"的协作模式。

- **游戏知识库构建**：
  - 集成结构化游戏数据：卡牌 (`cardlist.json`)、药水 (`potionlist.json`)、遗物 (`reliclist.json`)、状态效果 (`powerlist.json`)。
  - 收集并集成流派策略知识（如 Ironclad 常见卡组流派），供 LLM 参考。
  - 设计知识加载和查询接口，支持运行时知识检索。

- **种子记录与复现**：
  - 在日志中记录每局游戏的随机数种子，支持后续复现和分析。
  - 从 `START` 命令参数中捕获随机数种子并记录。

- **提示词工程框架**：
  - 设计场景化提示词模板（战斗、地图、商店、事件等）。
  - 实现状态到提示词的转换逻辑，集成游戏知识库内容。

#### GUI 增强原型（草图）

> 说明：在 v0.1 GUI 基础上，将 LLM 占位区升级为交互式建议面板。

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ SlayTheSpire LLM Bot - AI Assistant (v0.2)                                    │
├──────────────────────────────────────────────────────────────────────────────┤
│ Connection: CONNECTED | Handshake: READY_SENT | ready_for_command: TRUE      │
│ in_game: TRUE | screen_type: COMBAT | last_state_ts: 12:34:56                │
├───────────────────────────────┬──────────────────────────────────────────────┤
│ State（分类）                 │ Detail（Tabs）                                 │
│ - top-level                   │ ┌───────────────┬──────────────────────────┐ │
│   - available_commands        │ │ State JSON     │ Command Reference       │ │
│   - ready_for_command         │ ├───────────────┴──────────────────────────┤ │
│   - in_game                   │ │ {                                        │ │
│   - error                     │ │   "available_commands": [...],           │ │
│ - game_state                  │ │   "ready_for_command": true,             │ │
│   - summary                   │ │   "in_game": true,                       │ │
│   - combat_state              │ │   "game_state": { ... }                  │ │
│   - screen_state              │ │ }                                        │ │
│   - choice_list               │ │ (可滚动)                                  │ │
├───────────────────────────────────────────────────────────┬─────────────────┤
│ Command Input                                             │ Command History │
│ [ START IRONCLAD 0 ________________________________ ] [Send] │ 12:35:01 START…│
│                                                          │ 12:35:10 CHOOSE…│
├───────────────────────────────────────────────────────────┴─────────────────┤
│ LLM Suggestion（Interactive）                                                │
│ ┌─────────────────────────────────────────────────────────────────────────┐ │
│ │ Suggested action: PLAY Strike 0                                         │ │
│ │ Reason: Enemy has low HP, prioritize damage to eliminate threat.        │ │
│ │ [Use Suggestion]  [Refresh Suggestion]  [Configure LLM...]              │ │
│ └─────────────────────────────────────────────────────────────────────────┘ │
│ Seed: 1AS3DF... (Logged to: 2025-12-16-123456-bot.log)                     │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 非目标（Non-goals）

- 不实现全自动游戏循环（仍需要用户点击发送命令）。
- 不实现复杂的强化学习或蒙特卡洛树搜索算法。
- 不修改 `CommunicationMod` 代码或协议。
- 不实现多局游戏的批量测试或统计评估。

---

## 1. 一句话概括本版本实现的功能

**v0.2 在稳定通信闭环基础上，接入 LLM 提供实时游戏决策建议，集成结构化游戏知识库，并记录随机种子，实现从手动调试到智能辅助的升级。**

---

## 2. 用户功能变化（User Stories）

### 功能点列表型 User Stories（本迭代确认范围）

1. **LLM 实时建议生成与显示**
   用户可以在 GUI 中实时看到 LLM 根据当前游戏状态生成的建议动作和理由，替代原来的占位文本。

2. **点击建议快速执行**
   用户可以直接点击 LLM 建议区域的 "Use Suggestion" 按钮，将建议动作发送给游戏，无需手动输入。

3. **LLM 配置与管理**
   用户可以通过 GUI 配置 DeepSeek API 密钥、调整温度等参数（为其他 LLM 提供商预留接口）。

4. **游戏知识库集成**
   LLM 在生成建议时可以参考完整的游戏知识库，包括卡牌效果、药水用途、遗物能力、状态效果描述。

5. **流派策略知识支持**
   对于特定职业（如 Ironclad），LLM 可以参考常见卡组流派（如 Strength Stacking、Exhaust、Block Build）进行决策。

6. **游戏种子记录**
   每局游戏的随机数种子会被自动记录到日志文件中，支持后续复现相同对局进行分析。

7. **场景化提示词**
   针对不同游戏场景（战斗、地图、商店、事件等）提供优化的提示词模板，提高建议质量。

8. **建议刷新**
   用户可以手动刷新 LLM 建议，获取新的决策思路。

---

## 3. 技术/性能上的提升点

本迭代的技术重点在于**构建可扩展的 LLM 集成框架**和**游戏知识表示系统**：

- **模块化 LLM 集成**：设计独立的 LLM 模块，优先支持 DeepSeek API，同时为 OpenAI、Anthropic 等提供商预留接口。
- **提示词模板引擎**：实现可配置的提示词模板系统，支持动态状态填充和知识库注入。
- **知识库管理系统**：设计统一的知识加载、缓存和查询接口，支持后续扩展。
- **性能优化**：实现异步 LLM 调用、请求限流，避免阻塞 UI 或超出 API 速率限制。
- **错误处理**：当 LLM 服务不可用时，在 GUI 中清晰显示错误信息（如网络连接失败、API 密钥无效等），帮助用户诊断问题。

---

## 4. 这个版本如何推进最终目标（为什么有帮助）

v0.2 标志着项目从**通信验证阶段**进入**智能决策探索阶段**，为核心目标（LLM 自动化游玩 Slay the Spire）提供关键能力：

- **验证 LLM 决策可行性**：通过"人在回路"方式，验证 LLM 在真实游戏环境中能否生成合理建议，识别提示词工程和知识表示的问题。
- **构建决策基础设施**：提示词框架、知识库接口、状态解析器等组件为后续全自动化决策提供可复用基础。
- **积累领域知识**：在集成游戏知识库过程中，系统化整理游戏规则、策略、数据，为 LLM 提供准确领域知识。
- **建立评估基准**：通过记录种子和日志，可以复现对局，对比不同提示词或知识配置的效果，进行科学迭代。
- **降低自动化风险**：在人工监督下测试 LLM 建议，可以早期发现并修复问题，避免全自动模式下的灾难性失败。

---

## 5. 验收标准（Definition of Done）

本迭代完成的验收以"能稳定生成有参考价值的 LLM 建议"为准：

1. **LLM 配置与连接**
   - GUI 提供 DeepSeek API 配置界面（API 密钥、温度等参数）。
   - 程序能成功连接 DeepSeek API 并返回有效响应（架构为其他提供商预留接口）。

2. **实时建议生成**
   - 当游戏状态更新且 `ready_for_command` 为真时，自动触发 LLM 建议生成。
   - 建议包含具体动作（如 `PLAY Strike 0`）和简要理由。
   - 建议在 GUI 中正确显示，期望响应时间在10秒内，超时阈值设为30秒。

3. **建议交互执行**
   - 点击 "Use Suggestion" 按钮可将建议动作发送到游戏。
   - 发送后建议状态更新（如显示"已发送"），避免重复发送，并显示发送的时间。
   - 如果 LLM 生成建议超时（>30秒），在建议区域显示超时提示，并允许用户手动刷新。

4. **游戏知识库集成**
   - 程序启动时加载 `data/` 目录下的知识库文件（cardlist.json, potionlist.json, reliclist.json, powerlist.json）。
   - LLM 提示词中包含相关游戏知识的引用（如当前手牌的卡牌效果描述）。
   - 知识库缺失项有适当警告但不导致程序崩溃。

5. **流派策略支持**
   - 为 Ironclad 职业集成至少 2 种常见流派策略知识（从 Wiki 等来源提取），作为可选参考。
   - GUI 提供开关控制是否在提示词中包含流派策略知识，用户可自由开启/关闭此功能。

6. **种子记录**
   - 当用户通过 GUI 输入 `START` 命令时，程序自动解析命令中的种子参数（如果提供）。
   - 种子信息被记录到日志文件中，并在 GUI 底部显示（如 `Seed: XXXXXX`）。
   - 如果 `START` 命令未提供种子参数，显示"Seed: (not specified)"。

7. **场景化提示词**
   - 实现至少 3 类场景的提示词模板（战斗、地图、商店）。
   - 提示词能根据游戏状态动态填充相关信息。

8. **错误处理**
   - LLM API 调用失败时在 GUI 中显示具体错误信息（如网络连接失败、API 密钥无效、服务不可用等），帮助用户诊断。
   - 程序不会因为 LLM 调用失败而崩溃，但会保持错误状态直到问题解决。
   - 所有 LLM 调用都有适当的超时和重试机制。

---

## 6. 风险与待决问题（Risks / Open Questions）

### 风险（Risks）

- **API 成本与控制**：频繁调用 LLM API 可能产生高额费用，需要实现请求频率控制和成本监控。
- **响应延迟影响体验**：LLM 生成建议可能需要数秒，期间用户可能已经手动操作，造成建议过时。
- **知识库完整性与更新**：游戏知识库可能不完整或过时，影响建议质量；需要建立更新机制。
- **提示词工程复杂性**：设计有效的提示词需要多次迭代和测试，可能占用较多开发时间。
- **种子获取可靠性**：依赖于用户通过 GUI 输入 `START` 命令时包含种子参数，如果用户不提供或通过其他方式开始游戏，种子将无法记录。
- **跨平台配置管理**：API 密钥等敏感信息的安全存储和跨平台配置可能复杂。

### 待决问题（Open Questions）

1. **种子获取方式**：从 `START` 命令参数捕获。如果用户通过 GUI 输入 START 命令，解析其中的种子参数并记录到日志。

2. **流派知识粒度**：直接引用Wiki页面中的流派描述文本，并补充关键语句引导LLM注意力。例如：\"Strength Stacking: Focus on cards that increase Strength (like Limit Break) and high-damage attacks. Key cards: {card1}, {card2}, {card3}\"

参考 https://slay-the-spire.fandom.com/wiki/Ironclad

3. **提示词语言**：使用英文还是中文提示词？对建议质量和 API 成本的影响？

使用英文。

4. **性能优化策略**：是否缓存常见状态的建议？异步调用如何与 UI 刷新协调？

我认为暂时可以不用缓存。

5. **配置持久化**：DeepSeek API 配置（API 密钥、参数设置）如何安全持久化存储？

在配置文件（如config.json）中存储DeepSeek API密钥等设置。

---

## 7. 技术设计要点（参考 v0.1 技术设计文档风格）

> 注：详细技术设计将在单独的 `iteration-v0.2-tech-design.md` 中展开，此处列出核心模块。

### 7.1 LLM 模块设计

- `llm_client.py`：抽象 LLM 客户端接口，优先实现 DeepSeek 客户端，为其他提供商预留接口。
- `prompt_engine.py`：提示词模板管理和渲染引擎。
  - 对于不同的场景要实现不同的提示词。例如在选择卡牌的时候，需要有针对选牌场景的提示词，在战斗中需要有战斗场景的提示词。
- `suggestion_generator.py`：协调状态解析、提示词生成、LLM 调用、结果解析。

### 7.2 知识库模块设计

- `knowledge_base.py`：统一知识加载和查询接口。
- `data/` 目录结构：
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
  └── processors/        # 知识库构建脚本
  ```

`data/archetypes/ironclad.json` 格式示例：
```json
{
  "strength_stack": {
    "description": "Strength Stacking: Focus on cards that increase Strength (like Limit Break) and high-damage attacks.",
    "key_cards": ["Limit Break", "Inflame", "Spot Weakness"],
    "priority": "High damage attacks when strength is accumulated",
    "explaination": "This build focuses on increasing Icon Strength Strength and multiplying its power through the choice of attacks. Attacks that hit multiple creatures, or hit multiple times scale more effectively with Icon Strength Strength. \n Spot Weakness, Flex, Limit Break, Demon Form, and Inflame are cards that offer Icon Strength Strength. \n  A helpful tip with Flex, in particular, is that if you have an Icon Artifact Artifact before you use Flex, or trigger the effect of OrangePellets Orange Pellets after using Flex, you won't lose the Icon Strength Strength gained from it on the next turn. This gives Flex good synergy with sources of Icon Artifact Artifacts, such as ClockworkSouvenir Clockwork Souvenir or Panacea. \n
    Limit Break also allows you to benefit permanently from temporary strength effects such as Flex. \n
    Whirlwind/Heavy Blade, Sword Boomerang, Twin Strike, etc. are all cards that synergize well with Icon Strength Strength. \n
    Reaper becomes a very powerful healing tool with high Icon Strength Strength, especially when paired with a MagicFlower Magic Flower. \n
    Icon Vulnerable Vulnerability cards such as Bash, Trip, and Thunderclap work very well with the high damaging attacks offered to you with high Icon Strength Strength. \n
    If Limit Break is upgraded, you can cast it multiple times for exponential strength gain. Headbutt and a small deck size help you cast it more often. Relics and potions that grant some initial strength are very helpful in case you draw Limit Break within the first few turns."
  }
}
```

### 7.3 种子记录机制

- 在 `command_history.py` 或命令发送逻辑中监控 `START` 命令。
- 当用户发送 `START` 命令时，解析命令参数中的种子部分（格式：`START <PlayerClass> [AscensionLevel] [Seed]`）。
- 提取到的种子信息存储到日志上下文，并在 GUI 底部状态栏显示。
- 在日志系统增强，添加种子记录功能。

### 7.4 UI 增强

- `ui/llm_panel.py`：LLM 建议交互面板，替代现有占位区。
- `ui/config_dialog.py`：LLM 配置对话框。
- 状态栏显示种子信息和 LLM 连接状态。

### 7.5 配置管理

- 扩展 `config.py` 支持 LLM 配置。
- **v0.2实现**：在配置文件（如`config.json`）中存储DeepSeek API密钥等设置。
- **后续迭代**：可考虑加密存储或环境变量增强安全性。

