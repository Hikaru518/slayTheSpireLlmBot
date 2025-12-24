# Iteration v0.1 - CommunicationMod 通信闭环 + Python Debug GUI

- **版本号**：v0.1
- **文档完成时间**：2025-12-13

## 0. 背景与范围（Scope / Non-goals）

### 背景

- 本项目目标：使用 LLM 模型游玩 Slay the Spire，并逐步迭代到能够挑战尽可能高难度关卡。
- 本迭代约束：**不修改** `CommunicationMod`（第三方 Mod）代码；仅作为客户端使用其 stdin/stdout 协议与游戏通信。

### 本迭代范围（Scope）

- **通信闭环**：由 `CommunicationMod` 启动 Python 进程；Python 发送 `ready`；接收 JSON 状态；发送文本命令；循环往复。
- **调试 GUI（Tkinter）**：
  - 实时展示来自 `CommunicationMod` 的状态 JSON，并做基础分类展示（如 `available_commands` / `ready_for_command` / `in_game` / `game_state` / `error`）。
  - 提供命令参考与命令输入/发送能力，并显示命令历史。
  - 预留 “LLM 操作建议与理由” 的展示区域（本迭代不接入真实 LLM）。

#### GUI 原型（草图）

> 说明：本迭代采用 **Tab** 承载“状态详情（原始 JSON）”与“命令参考”，以节省布局空间；状态详情以**原始 JSON**为准。

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ SlayTheSpire LLM Bot - Debug GUI (v0.1)                                      │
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
│                               │ └──────────────────────────────────────────┘ │
├───────────────────────────────────────────────────────────┬─────────────────┤
│ Command Input                                             │ Command History │
│ [ START IRONCLAD 0 ________________________________ ] [Send] │ 12:35:01 START…│
│                                                          │ 12:35:10 CHOOSE…│
│                                                          │ 12:35:22 PLAY…  │
├───────────────────────────────────────────────────────────┴─────────────────┤
│ LLM Suggestion（placeholder）                                                 │
│ Suggested action: (TBD)                                                      │
│ Reason: (TBD)                                                                │
└──────────────────────────────────────────────────────────────────────────────┘
```


### 非目标（Non-goals）

- 不实现自动游玩（策略/搜索/强化学习/自动循环刷局）。
- 不实现离线评估、对局回放/录制数据管线。
- 不对 `CommunicationMod` 做任何改动（包括协议与新增字段/命令）。

---

## 1. 一句话概括本版本实现的功能

**v0.1 实现一个由 CommunicationMod 启动的 Python（Tkinter）调试客户端：实时展示游戏状态 JSON、支持手动发送命令并记录历史，并预留 LLM 操作建议展示区域，从而跑通与游戏的通信闭环。**

> 说明：本节已确认。后续章节会在你逐段确认后补全。

---

## 2. 用户功能变化（User Stories）

### 功能点列表型 User Stories（本迭代确认范围）

1. **实时状态查看（原始 JSON）**  
   用户可以在 GUI 中实时看到来自 `CommunicationMod` 的完整状态 JSON（含 `available_commands` / `ready_for_command` / `in_game` / `game_state` / `error`），以便确认当前游戏端在“说什么”以及是否可交互。

2. **状态分类展示（便于 Debug）**  
   GUI 可以把状态拆成几个固定分区展示（例如“连接/握手”“可用命令”“错误”“game_state 摘要”“combat_state”“screen_state”“choice_list”），以便用户不需要每次都在大 JSON 里找字段。

3. **命令参考文档（内置）**  
   GUI 内置一份命令参考（至少覆盖 `START/PLAY/END/CHOOSE/POTION/PROCEED/RETURN/KEY/CLICK/WAIT/STATE` 的语法、索引规则、示例），用户在调试时无需频繁翻外部文档。

4. **命令输入与发送**  
   用户可以在 GUI 里输入一条命令并发送给游戏（通过 stdout），以便手动推进对局与验证命令有效性。

5. **命令历史查看**  
   GUI 自动记录用户发送过的命令（时间戳、原文、发送结果/错误），并以列表方式展示，以便用户复盘操作并辅助定位问题。

8. **LLM 建议占位区（不接入）**  
   GUI 预留一个“建议操作 + 理由”的展示区域（先由手动文本/占位内容填充），以便下一轮接入 LLM 后可以无缝显示建议而不改 UI 布局。

---

## 3. 技术/性能上的提升点

本迭代的技术重点不在“AI 决策质量”，而在于把 **通信链路 + 可视化调试体验** 做到稳定、可扩展。

---

## 4. 这个版本如何推进最终目标（为什么有帮助）

这个版本通过“**可观测 + 可控**”的方式，把最终目标拆解为可迭代的工程路径：

- **验证核心可行性**：先跑通 `CommunicationMod` 的 stdin/stdout 协议与命令集，确认我们确实能稳定获取状态并施加动作，这是后续任何 AI 自动化的前置条件。
- **建立调试与对齐工具**：GUI 能直接看到“模型将来会看到的状态”和“将来会发出的命令”，让我们在接入 LLM 之前先把字段理解、命令语义、索引规则等对齐清楚。
- **降低后续迭代风险**：当下一轮引入 LLM 建议/自动决策时，如果出现异常行为或卡死，可以回到本版本的 GUI 进行人工复现与定位，而不是在黑盒里猜。
- **为自动化铺路（不提前做）**：命令参考、历史记录、状态分类这些基础能力，会在后续演进为“工具调用接口、日志/数据、评估回放”的基座，但本版本刻意不扩张范围。

---

## 5. 验收标准（Definition of Done）

本迭代完成的验收以“能稳定调试与手动闭环”为准：

1. **可启动与握手**
   - 该 Python 程序可被 `CommunicationMod` 作为外部进程启动（无需改动 Mod）。
   - 程序启动后会自动向 stdout 发送一次 `ready`（含换行，并 flush）。

2. **状态接收与展示（原始 JSON）**
   - 程序能够持续从 stdin 按行读取状态，并在 GUI 中显示**最新一条**状态的原始 JSON（可滚动）。
   - GUI 顶部能显示基本连接信息（至少包含：`ready_for_command`、`in_game`、最近状态更新时间；若能解析到 `screen_type` 也一并展示）。

3. **状态分类视图**
   - GUI 左侧存在“State（分类）”区域，至少能固定展示：
     - top-level：`available_commands` / `ready_for_command` / `in_game` / `error`
     - game_state 常用项：`screen_type` / `choice_list`（当存在时）

4. **Tabs：状态详情与命令参考**
   - GUI 的详情区域至少包含两个 Tab：**State JSON** 与 **Command Reference**。
   - Command Reference Tab 至少包含本文档中列出的命令集合的语法与示例（`START/PLAY/END/CHOOSE/POTION/PROCEED/RETURN/KEY/CLICK/WAIT/STATE`）。

5. **命令输入与发送**
   - GUI 存在命令输入框与 Send 按钮；点击 Send 会将命令原文输出到 stdout（带换行并 flush）。
   - 发送后命令会进入“命令历史”列表。

6. **命令历史查看**
   - GUI 显示命令历史列表，至少包含：时间戳 + 命令文本。
   - 若后续状态中出现 `error` 字段，GUI 能在状态显示区域看到该错误信息。

7. **LLM 建议占位区**
   - GUI 存在一个独立区域用于展示“Suggested action / Reason”的占位文本（不要求接入任何 LLM）。

---

## 6. 风险与待决问题（Risks / Open Questions）

### 风险（Risks）

- **外部进程启动配置不确定**：`CommunicationMod` 通过配置里的 `command=...` 启动外部进程；不同系统/安装方式下 Python 可执行文件路径、工作目录、引号转义规则可能导致启动失败。
- **跨平台路径/环境差异**：如果游戏运行在 Windows，而开发环境在 WSL/Linux，`command` 所在环境与路径语义可能不同，需明确“由谁启动、在哪个 OS 上启动”。
- **stdin/stdout 混杂输出**：任何写到 stdout 的调试日志都会被 `CommunicationMod` 当作命令读取，导致协议污染；需要严格区分 stdout（只发命令/ready）与 stderr（打日志）。
- **JSON 体量与刷新频率**：状态 JSON 可能较大且更新频繁，若 GUI 每次全量渲染会卡顿；需要控制刷新策略（本迭代至少保证“可用”，性能优化可后置）。
- **索引与命令语义易误用**：例如 `PLAY` 的手牌索引规则与 `CHOOSE` 的索引规则不同（1-based/0-based 混用），容易造成越界或无效命令。

### 待决问题（Open Questions）

1. **运行环境确认**：Slay the Spire + `CommunicationMod` 实际运行在什么系统（Windows/Linux/Steam Deck）？Python GUI 进程将由同一系统启动吗？
2. **启动命令约定**：我们是否约定使用 `python -u /abs/path/to/gui.py`（禁缓冲）以及固定工作目录？是否需要在文档中固定示例命令（含引号规则）？
3. **最低可用 UI 细节**：State 分类视图是“固定字段展示”为主，还是允许用户自定义关注字段（本迭代建议固定，后续再扩展）？


