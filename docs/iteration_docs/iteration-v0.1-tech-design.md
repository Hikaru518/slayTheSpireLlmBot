# Iteration v0.1 - Technical Design（CommunicationMod 通信闭环 + Python Debug GUI）

- **版本号**：v0.1
- **文档状态**：已完成（已逐章讨论确认并补全）
- **关联目标文档**：`docs/iteration-v0.1-goals.md`
- **文档时间**：2025-12-13

---

## 目录（Table of Contents）

- [Iteration v0.1 - Technical Design（CommunicationMod 通信闭环 + Python Debug GUI）](#iteration-v01---technical-designcommunicationmod-通信闭环--python-debug-gui)
  - [目录（Table of Contents）](#目录table-of-contents)
  - [1. 概述](#1-概述)
    - [1.1 目标与非目标（Scope / Non-goals）](#11-目标与非目标scope--non-goals)
    - [1.2 关键约束与假设](#12-关键约束与假设)
    - [1.3 术语与约定](#13-术语与约定)
  - [2. 技术选型（Tech Stack \& Rationale）](#2-技术选型tech-stack--rationale)
    - [2.1 总体架构选择](#21-总体架构选择)
    - [2.2 技术栈清单](#22-技术栈清单)
    - [2.3 GUI 框架选择：Tkinter/ttk（与替代方案对比）](#23-gui-框架选择tkinterttk与替代方案对比)
    - [2.4 数据流转（Data Flow）](#24-数据流转data-flow)
      - [2.4.1 外部数据流（进程边界）](#241-外部数据流进程边界)
      - [2.4.2 内部数据流（Python Client 内部）](#242-内部数据流python-client-内部)
      - [2.4.3 关键数据对象/队列](#243-关键数据对象队列)
    - [2.5 并发与通信模型](#25-并发与通信模型)
      - [2.5.1 stdin 读取线程](#251-stdin-读取线程)
      - [2.5.2 消息队列（线程安全通信）](#252-消息队列线程安全通信)
      - [2.5.3 主线程 `after()` 刷新机制](#253-主线程-after-刷新机制)
    - [2.6 可观测性与日志策略（stdout/stderr 分离）](#26-可观测性与日志策略stdoutstderr-分离)
    - [2.7 配置与启动约定（被 CommunicationMod 启动）](#27-配置与启动约定被-communicationmod-启动)
      - [2.7.1 CommunicationMod 配置（SpireConfig）](#271-communicationmod-配置spireconfig)
      - [2.7.2 工作目录假设](#272-工作目录假设)
      - [2.7.3 缓冲策略（`python -u`）](#273-缓冲策略python--u)
      - [2.7.4 启动命令推荐格式（Windows）](#274-启动命令推荐格式windows)
  - [3. 系统设计（Architecture）](#3-系统设计architecture)
    - [3.1 进程边界与数据流](#31-进程边界与数据流)
      - [3.1.1 进程边界](#311-进程边界)
      - [3.1.2 数据流方向](#312-数据流方向)
      - [3.1.3 进程生命周期](#313-进程生命周期)
      - [3.1.4 协议约束（关键）](#314-协议约束关键)
    - [3.2 模块划分（建议）](#32-模块划分建议)
      - [3.2.1 模块列表](#321-模块列表)
      - [3.2.2 模块依赖关系](#322-模块依赖关系)
      - [3.2.3 模块间通信](#323-模块间通信)
    - [3.3 关键时序（Handshake / Loop）](#33-关键时序handshake--loop)
      - [3.3.1 启动握手阶段](#331-启动握手阶段)
      - [3.3.2 持续游戏循环阶段](#332-持续游戏循环阶段)
      - [3.3.3 异常与终止时序](#333-异常与终止时序)
    - [3.4 状态刷新与性能策略](#34-状态刷新与性能策略)
      - [3.4.1 状态保留策略（只保留最新）](#341-状态保留策略只保留最新)
      - [3.4.2 刷新节流策略](#342-刷新节流策略)
      - [3.4.3 UI 渲染优化](#343-ui-渲染优化)
      - [3.4.4 性能监控与调优（v0.1 暂不实现）](#344-性能监控与调优v01-暂不实现)
    - [3.5 错误处理策略](#35-错误处理策略)
      - [3.5.1 JSON 解析失败](#351-json-解析失败)
      - [3.5.2 stdin EOF（CommunicationMod 关闭 stdin）](#352-stdin-eofcommunicationmod-关闭-stdin)
      - [3.5.3 状态中的 `error` 字段](#353-状态中的-error-字段)
      - [3.5.4 协议污染防护](#354-协议污染防护)
      - [3.5.5 日志文件创建失败](#355-日志文件创建失败)
      - [3.5.6 GUI 初始化失败](#356-gui-初始化失败)
      - [3.5.7 队列异常（理论上不应发生）](#357-队列异常理论上不应发生)
  - [4. UI 设计（对应 v0.1 原型）](#4-ui-设计对应-v01-原型)
    - [4.1 顶部状态栏（Connection/Handshake/ready\_for\_command/in\_game/screen\_type/last\_state\_ts）](#41-顶部状态栏connectionhandshakeready_for_commandin_gamescreen_typelast_state_ts)
    - [4.2 左侧 State（分类）区域：固定字段映射](#42-左侧-state分类区域固定字段映射)
    - [4.3 右侧 Tabs](#43-右侧-tabs)
      - [4.3.1 Tab：State JSON（原始 JSON）](#431-tabstate-json原始-json)
      - [4.3.2 Tab：Command Reference（内置命令参考）](#432-tabcommand-reference内置命令参考)
    - [4.4 底部：Command Input 与 Command History](#44-底部command-input-与-command-history)
    - [4.5 LLM Suggestion 占位区（不接入模型）](#45-llm-suggestion-占位区不接入模型)
    - [4.6 右侧 Logs 面板](#46-右侧-logs-面板)
  - [5. 任务拆解（Milestones / Task Breakdown）](#5-任务拆解milestones--task-breakdown)
    - [5.1 拆解原则](#51-拆解原则)
    - [5.2 任务概览表（按顺序）](#52-任务概览表按顺序)
    - [5.3 逐任务详细说明](#53-逐任务详细说明)
      - [T1：日志配置模块](#t1日志配置模块)
      - [T2：协议传输层基础](#t2协议传输层基础)
      - [T3：状态存储模块](#t3状态存储模块)
      - [T4：基础 GUI 窗口](#t4基础-gui-窗口)
      - [T5：状态接收与展示（State JSON Tab）](#t5状态接收与展示state-json-tab)
      - [T6：状态分类视图](#t6状态分类视图)
      - [T7：顶部状态栏](#t7顶部状态栏)
      - [T8：命令输入与发送](#t8命令输入与发送)
      - [T9：命令历史](#t9命令历史)
      - [T10：命令参考 Tab](#t10命令参考-tab)
      - [T11：Logs 面板](#t11logs-面板)
      - [T12：LLM 占位区](#t12llm-占位区)
      - [T13：主入口整合](#t13主入口整合)
  - [6. 验收与测试计划（对齐 Definition of Done）](#6-验收与测试计划对齐-definition-of-done)
    - [6.1 启动与握手验证（对应 DoD 1）](#61-启动与握手验证对应-dod-1)
    - [6.2 状态接收与展示验证（对应 DoD 2）](#62-状态接收与展示验证对应-dod-2)
    - [6.3 状态分类视图验证（对应 DoD 3）](#63-状态分类视图验证对应-dod-3)
    - [6.4 Tabs 验证（对应 DoD 4）](#64-tabs-验证对应-dod-4)
    - [6.5 命令输入与发送验证（对应 DoD 5）](#65-命令输入与发送验证对应-dod-5)
    - [6.6 命令历史查看验证（对应 DoD 6）](#66-命令历史查看验证对应-dod-6)
    - [6.7 LLM 建议占位区验证（对应 DoD 7）](#67-llm-建议占位区验证对应-dod-7)
    - [6.8 回归清单（防协议污染 / UI 不冻结）](#68-回归清单防协议污染--ui-不冻结)
  - [7. 风险与开放问题（Risks / Open Questions）](#7-风险与开放问题risks--open-questions)
    - [7.1 风险与应对](#71-风险与应对)
      - [7.1.1 外部进程启动配置不确定](#711-外部进程启动配置不确定)
      - [7.1.2 跨平台路径/环境差异](#712-跨平台路径环境差异)
      - [7.1.3 stdin/stdout 混杂输出（协议污染）](#713-stdinstdout-混杂输出协议污染)
      - [7.1.4 JSON 体量与刷新频率](#714-json-体量与刷新频率)
      - [7.1.5 索引与命令语义易误用](#715-索引与命令语义易误用)
      - [7.1.6 日志文件创建失败](#716-日志文件创建失败)
      - [7.1.7 GUI 初始化失败](#717-gui-初始化失败)
    - [7.2 待决问题（已确认 vs 未确认）](#72-待决问题已确认-vs-未确认)
      - [7.2.1 已确认的问题](#721-已确认的问题)
      - [7.2.2 未确认的问题（v0.1 暂不处理，后续迭代考虑）](#722-未确认的问题v01-暂不处理后续迭代考虑)

---

## 1. 概述

### 1.1 目标与非目标（Scope / Non-goals）

- **目标（v0.1）**
  - 由 `CommunicationMod` 在 **Windows** 上启动 Python 进程（带 GUI 的调试客户端）。
  - Python 启动后，通过 **stdout** 发送一次 `ready`（带换行并 flush）。
  - 持续从 **stdin** 按行接收状态 JSON，并在 GUI 中展示**最新一条**状态的原始 JSON（可滚动）。
  - GUI 支持手动输入命令并通过 **stdout** 发送（带换行并 flush），并记录命令历史。
  - GUI 内置命令参考（至少覆盖 `START/PLAY/END/CHOOSE/POTION/PROCEED/RETURN/KEY/CLICK/WAIT/STATE` 的语法、索引规则与示例）。
  - GUI 预留 LLM 建议展示区（仅占位，不接入真实 LLM）。
- **非目标（v0.1）**
  - 不实现自动游玩（策略/搜索/强化学习/自动循环刷局）。
  - 不实现离线评估、对局回放/录制数据管线。
  - 不对 `CommunicationMod` 做任何改动（包括协议与新增字段/命令）。

### 1.2 关键约束与假设

- **运行环境假设（已确认）**
  - Slay the Spire + `CommunicationMod` 实际运行在 **Windows**。
  - Python GUI 进程由 **Windows 端的 `CommunicationMod`** 启动（同机同系统）。
- **版本与依赖策略（已确认）**
  - Python 最低支持 **3.10+**。
  - 允许引入第三方依赖；但 v0.1 的第一优先级是“可被稳定启动 + 协议不被污染 + UI 不冻结”，因此依赖应控制在**少量、易安装、无复杂运行时前置条件**。
- **协议与输出约束（强约束，必须遵守）**
  - **stdout**：只允许输出协议内容（仅 `ready` 与“命令文本”两类输出；其他任何信息都不允许写到 stdout）。
  - **stderr**：用于日志与调试输出，避免被 Mod 误当作命令导致协议污染。
- **可观测性默认策略（已确认）**
  - 默认启用**文件日志**，并在 GUI 右侧面板提供 **Logs 面板**实时展示日志流；同时保留 stderr 输出作为启动期/异常期的兜底观测通道。
- **启动不确定性（风险点）**
  - `CommunicationMod` 通过配置 `command=...` 启动外部进程；Windows 下的 Python 可执行文件路径、工作目录、引号转义规则可能导致启动失败或行为不一致，需要在“启动约定”章节明确推荐写法与排障方法。
- **性能与刷新假设**
  - 状态 JSON 可能较大且更新频繁；v0.1 目标是“可用且不冻结”。性能优化以“只保留最新状态 + 主线程节流刷新”为基本策略，高阶优化（增量渲染/更复杂的节流策略）后置。

### 1.3 术语与约定

- **状态（State）**：`CommunicationMod` 通过 stdin 逐行发送的 JSON 对象。
- **最新状态（Latest State）**：GUI 只保留并展示最近一次成功接收/解析的状态；必要时可额外保留“最后一次原始文本行”用于排障。
- **握手（Handshake）**：Python 启动后发送一次 `ready`，表示客户端就绪。
- **可交互标志**
  - `ready_for_command`：提示“此刻可安全发送命令”的布尔值（若缺失按保守策略处理）。
  - `available_commands`：状态中列出的可用命令集合（用于展示/参考；v0.1 不将其作为强校验唯一依据）。
- **screen_type**：用于指示当前屏幕/阶段类型的字段（若存在则在 GUI 顶部展示；缺失时降级显示为 unknown）。
- **命令（Command）**：GUI 用户输入并发送到 stdout 的一行文本（例如 `START ...`、`PLAY ...` 等）。
- **错误（error）**：状态 JSON 中的 `error` 字段（若存在需在 GUI 中明显展示以辅助调试）。

---

## 2. 技术选型（Tech Stack & Rationale）

### 2.1 总体架构选择

v0.1 的核心约束是：在 **Windows** 上由 `CommunicationMod` 稳定拉起进程、严格保证 **stdout 不被污染**、并做到“持续读状态 + UI 不冻结”。基于此，考虑两个可选方案：

- **方案对比表（结论导向）**

| 维度 | 方案 A：单进程（UI 主线程 + IO 线程） | 方案 B：多进程（GUI + IO/协议 分离） |
|---|---|---|
| 启动稳定性（Windows + 被 Mod 拉起） | 高：仅启动一个进程，链路短 | 中/低：spawn/入口/子进程管理更易踩坑 |
| 实现复杂度 | 低：`threading` + `queue` + `after()` | 高：IPC、进程生命周期、清理、日志汇聚 |
| 协议安全（stdout 不污染） | 易保证：统一封装 stdout 输出点 | 可保证但更复杂：多进程下需额外约束与路由 |
| UI 不冻结 | 高：IO 放线程，UI 用 `after()` 刷新 | 高：GUI 进程更纯粹，但 IPC 可能引入延迟/背压 |
| 调试/排障成本 | 低：单进程日志与状态聚合简单 | 中/高：多进程日志与时序关联更麻烦 |
| 故障隔离 | 中：单点进程崩溃影响全部 | 高：UI/IO 可相互隔离，支持更强降级策略 |
| 扩展性（后续接入 LLM/策略/计算） | 中：可先在线程内扩展，重计算需谨慎 | 高：天然适合隔离计算与资源占用 |
| 对 v0.1 目标匹配度 | 高（推荐） | 中（不作为 v0.1 默认） |

- **方案 A：单进程（v0.1 采用）**
  - **结构**：一个 Python 进程内运行 Tkinter 主线程（UI）+ 后台 IO 线程（读取 stdin）；通过 `queue.Queue` 把“新状态/日志/事件”投递到主线程，主线程用 `after()` 刷新 UI。
  - **优点**
    - **复杂度最低**：线程 + 队列即可满足“持续读 stdin + UI 响应”。
    - **启动最稳**：`CommunicationMod` 只需启动一个进程，减少 Windows 下的入口/子进程管理问题。
    - **排障最直观**：日志、状态与 UI 同进程，定位问题链路短。
  - **缺点**
    - 必须严格保证 **Tk 组件仅在主线程操作**（通过队列/`after()` 统一刷新）。
    - 单点故障：进程崩溃时 UI 与 IO 同时失效（可通过捕获异常 + 日志缓解）。

- **方案 B：多进程（v0.1 不采用，作为可选演进方向）**
  - **结构**：GUI 进程与协议/IO 进程分离，通过 IPC（`multiprocessing.Queue`/pipe/本地 socket 等）通信。
  - **优点**
    - **隔离性更强**：UI 与 IO 故障彼此隔离，更易做“局部重启/降级提示”。
    - 职责边界更清晰：未来接入 LLM/策略时更易隔离与扩展。
  - **缺点**
    - **Windows 复杂度显著上升**：`multiprocessing` 默认 spawn，入口组织、子进程启动、清理与日志汇聚更易踩坑；被 Mod 启动时失败模式更多。
    - 需要额外处理 IPC、背压、退出同步等工程细节，v0.1 收益不明显。

- **结论（v0.1 选择理由）**：采用**方案 A 单进程**，以最小复杂度覆盖 v0.1 的关键风险面（启动稳定性、stdout 协议安全、UI 不冻结）。
- **后续演进**：若后续需要更强隔离或引入更复杂的后台计算，可将协议/IO 层演进为独立进程，并通过**本地 socket / IPC** 与 GUI 通信。

### 2.2 技术栈清单

v0.1 以“**被 `CommunicationMod` 在 Windows 稳定拉起** + **stdout 协议安全** + **UI 不冻结**”为第一优先级，因此默认选择**标准库优先、零第三方硬依赖**的技术栈；第三方库仅作为后续迭代的可选增强项记录在本文，便于未来按需引入。

- **语言/运行时**
  - Python **3.10+**（已确认）

- **GUI**
  - `tkinter` / `tkinter.ttk`：窗口、布局、Tabs、Text/Tree/List 等基础控件

- **并发与事件驱动**
  - `threading`：后台 IO 线程读取 stdin
  - `queue`：跨线程投递（状态更新、日志行、事件）
  - Tkinter `after()`：主线程定时消费队列并刷新 UI（确保 Tk 线程安全）

- **协议与 I/O**
  - `sys`：`stdin`/`stdout`/`stderr`（stdout 只写 `ready`/命令；stderr 写日志）
  - `time` / `datetime`：时间戳、节流、状态更新时间展示

- **JSON 处理**
  - `json`：解析状态与 pretty print（v0.1 只需“可用且稳定”）

- **日志与诊断**
  - `logging`、`logging.handlers`：stderr + rotating file + GUI Logs（见 `### 2.5`）
  - `traceback`：异常栈格式化

- **路径与配置**
  - `pathlib`、`os`：定位 `%LOCALAPPDATA%`、创建日志目录、处理路径

- **类型与数据结构（可选但推荐）**
  - `typing`、`dataclasses`：用于内部状态对象与消息类型定义，提升可维护性

> **后续迭代的可选增强（v0.1 不引入，仅记录）**
>
> - `orjson`：更快的 JSON loads/dumps（适合状态 JSON 很大且频繁格式化导致卡顿时）；代价是原生扩展依赖与安装/分发复杂度上升。
> - `ttkbootstrap`：更现代的 ttk 主题与组件外观；代价是第三方依赖与兼容性/打包成本。
> - `pygments`：为 JSON/日志提供语法高亮展示；代价是依赖增大与 UI 渲染复杂度上升。

### 2.3 GUI 框架选择：Tkinter/ttk（与替代方案对比）

v0.1 的 GUI 需求是：**实时展示状态 JSON、命令输入/历史、Logs 面板、命令参考**。考虑三个可选方案：

- **方案 A：Tkinter/ttk（v0.1 采用）**
  - **结构**：Python 标准库内置，无需额外安装；`tkinter.ttk` 提供更现代的组件（Tab、Tree、Label 等）。
  - **优点**
    - **零依赖**：Python 自带，启动最稳，符合“被 Mod 在 Windows 稳定拉起”的第一优先级。
    - **轻量**：进程占用小、启动快。
    - **跨平台原生支持**：Windows/Linux/macOS 无需额外配置。
    - **文档与示例充足**：学习曲线平缓。
  - **缺点**
    - **外观较传统**（可用 ttk 改善，但不如 PyQt/Web 现代）。
    - **复杂布局/动画能力有限**（v0.1 不需要复杂 UI）。
    - **大 JSON 渲染性能一般**（v0.1 可接受，后续可优化）。

- **方案 B：PyQt/PySide（v0.1 不采用）**
  - **结构**：需要安装 `PyQt5/PyQt6` 或 `PySide2/PySide6`（第三方依赖）。
  - **优点**
    - **外观更现代、布局更灵活**。
    - **性能与功能更强**（表格、富文本、动画等）。
  - **缺点**
    - **第三方依赖**：需要安装，可能涉及许可/分发问题；被 Mod 启动时失败模式更多。
    - **体积与启动成本更高**。
    - **对 v0.1 的收益不明显**（v0.1 不需要复杂 UI）。

- **方案 C：Web 前端（本地，v0.1 不采用）**
  - **结构**：Python 后端（Flask/FastAPI）+ 本地浏览器（`webview`/`cefpython`）或内嵌浏览器组件。
  - **优点**
    - **UI 灵活**，可用现代前端技术（React/Vue 等）。
    - **前后端分离**，便于扩展。
  - **缺点**
    - **依赖复杂**：需要 Web 框架 + 浏览器运行时（`webview`/`cefpython` 等），启动与资源占用更高。
    - **调试链路更长**（前后端分离）。
    - **对 v0.1 的收益不明显**（v0.1 不需要复杂 UI）。

- **结论（v0.1 选择理由）**：采用**方案 A Tkinter/ttk**，以零依赖、启动最稳、功能足够覆盖 v0.1 需求（状态展示、命令输入、历史、Logs 面板）为优先。
- **后续演进**：若后续需要更现代 UI 或复杂交互，可引入 `ttkbootstrap`（轻量增强）或迁移到 PyQt/Web（重架构）。

### 2.4 数据流转（Data Flow）

v0.1 的数据流转分为**外部数据流**与**内部数据流（Python Client 内部）**两层，通过队列与主线程 `after()` 机制实现线程安全与 UI 响应。

#### 2.4.1 外部数据流（进程边界）

- **CommunicationMod → Python Client（状态接收）**
  - `CommunicationMod` 通过 **stdin** 逐行发送状态 JSON（每行一个完整 JSON 对象）。
  - Python Client 的**后台 IO 线程**持续从 `sys.stdin` 按行读取（`readline()`），解析 JSON 后投递到内部队列。
- **Python Client → CommunicationMod（命令发送）**
  - Python Client 通过 **stdout** 发送两类内容：
    1. **握手**：启动时发送一次 `ready`（带换行并 flush）。
    2. **命令**：用户输入命令后，主线程将命令文本写入 `sys.stdout`（带换行并 flush）。
  - **严格约束**：stdout 只允许输出上述两类内容；任何日志/调试信息必须走 stderr，避免协议污染。

**外部数据流时序图**：

```mermaid
sequenceDiagram
    participant CM as CommunicationMod
    participant PC as Python Client<br/>(stdin/stdout)

    Note over CM,PC: 进程启动阶段
    CM->>PC: 启动 Python 进程<br/>(通过 command=...)
    PC->>PC: 初始化 GUI + IO 线程
    PC->>CM: stdout: "ready\n" (flush)
    Note over CM: 收到 ready，握手完成

    Note over CM,PC: 游戏循环阶段
    loop 持续游戏循环
        CM->>PC: stdin: 状态 JSON 行<br/>({"available_commands": [...], ...})
        Note over PC: IO 线程读取并解析 JSON<br/>投递到 state_queue
        Note over PC: 主线程更新 UI<br/>(State JSON Tab / 分类视图)
        Note over PC: 用户输入命令
        PC->>CM: stdout: "START IRONCLAD 0\n" (flush)
        Note over CM: 执行命令，更新游戏状态
    end

    Note over CM,PC: 错误处理
    alt JSON 解析失败
        CM->>PC: stdin: 无效 JSON 行
        Note over PC: 记录错误日志 (stderr)<br/>丢弃该行，继续读取
    end
```

#### 2.4.2 内部数据流（Python Client 内部）

**内部数据流模块关系图**：

```mermaid
flowchart TB
    subgraph ExtProc["外部进程"]
        CM[CommunicationMod]
    end
    
    subgraph PythonClient["Python Client 进程"]
        subgraph IOThread["后台 IO 线程"]
            STDIN["stdin 读取线程<br/>sys.stdin.readline"]
            JSON_PARSER["JSON 解析<br/>json.loads"]
        end
        
        subgraph Queues["消息队列（线程安全）"]
            STATE_Q["state_queue<br/>queue.Queue"]
            LOG_Q["log_queue<br/>queue.Queue"]
        end
        
        subgraph MainThread["主线程（Tkinter）"]
            MAIN["主线程<br/>after定时刷新"]
            UI_STATE["State JSON Tab<br/>+ 分类视图<br/>+ 顶部状态栏"]
            UI_CMD["Command Input<br/>+ Command History"]
            UI_LOG["Logs 面板"]
            LATEST_STATE["latest_state<br/>最新状态 dict"]
            CMD_HISTORY["command_history<br/>命令历史列表"]
        end
        
        subgraph LogSystem["日志系统"]
            LOGGER["logging 模块"]
            HANDLER_STDERR["StreamHandler<br/>stderr"]
            HANDLER_FILE["FileHandler<br/>日志文件（按时间命名）"]
            HANDLER_GUI["自定义 Handler<br/>→ log_queue"]
        end
        
        STDIN -->|"读取 JSON 行"| JSON_PARSER
        JSON_PARSER -->|"成功: 状态 dict"| STATE_Q
        JSON_PARSER -->|"失败: 错误日志"| LOGGER
        
        STATE_Q -->|"定时消费"| MAIN
        MAIN -->|"更新"| LATEST_STATE
        LATEST_STATE -->|"渲染"| UI_STATE
        
        UI_CMD -->|"用户输入命令"| MAIN
        MAIN -->|"写入 stdout"| CM
        MAIN -->|"追加"| CMD_HISTORY
        CMD_HISTORY -->|"显示"| UI_CMD
        
        LOGGER --> HANDLER_STDERR
        LOGGER --> HANDLER_FILE
        LOGGER --> HANDLER_GUI
        HANDLER_GUI -->|"格式化日志行"| LOG_Q
        LOG_Q -->|"定时消费"| MAIN
        MAIN -->|"append"| UI_LOG
        
        CM -->|"状态 JSON 行"| STDIN
        MAIN -->|"命令文本"| CM
    end
    
    classDef ioThread fill:#e1f5ff
    classDef mainThread fill:#fff4e1
    classDef queue fill:#e8f5e9
    classDef dataStore fill:#f3e5f5
    
    class STDIN,JSON_PARSER ioThread
    class MAIN,UI_STATE,UI_CMD,UI_LOG mainThread
    class STATE_Q,LOG_Q queue
    class LATEST_STATE,CMD_HISTORY dataStore
```

> **说明**：**数据存储**（`latest_state` 和 `command_history`）都在**主线程（Tkinter）**中，与 UI 组件在同一线程，无需额外同步。图中用不同颜色仅用于区分“数据存储”与“UI 组件”的概念。
> 
> - **`latest_state`**：存储在**主线程的内存变量**中（Python `dict` 对象），进程退出后数据丢失（v0.1 不持久化）。
> - **`command_history`**：存储在**主线程的内存列表**中（Python `list` 对象），进程退出后数据丢失（v0.1 不持久化）。

- **状态接收路径**
  1. **stdin 读取线程**：持续从 `sys.stdin.readline()` 读取状态 JSON 行。
  2. **JSON 解析**：尝试 `json.loads()` 解析；若失败则记录错误日志，丢弃该行。
  3. **投递到队列**：解析成功后将状态对象（dict）投递到 `state_queue`（`queue.Queue`）。
  4. **主线程消费**：主线程通过 `after()` 定时（例如每 100ms）从 `state_queue` 消费最新状态（**只保留最新一条，旧状态丢弃**）。
  5. **更新 UI**：主线程更新以下 UI 组件（线程安全）：
     - **State JSON Tab**：显示最新状态的原始 JSON（pretty print）。
     - **左侧分类视图**：提取并展示 `available_commands` / `ready_for_command` / `in_game` / `error` / `screen_type` 等字段。
     - **顶部状态栏**：显示连接状态、`ready_for_command`、`in_game`、`screen_type`、最近状态更新时间。

- **命令发送路径**
  1. **用户输入**：用户在 GUI 命令输入框输入命令文本。
  2. **主线程处理**：用户点击 Send 按钮（或按 Enter）后，主线程获取输入框文本。
  3. **stdout 发送**：主线程将命令文本写入 `sys.stdout`（带换行并 `flush()`）。
  4. **记录历史**：将命令（时间戳 + 命令文本）追加到 `command_history`（内存列表，可限制最大条数）。
  5. **更新 UI**：主线程更新 **Command History** 视图，显示最新命令。

- **日志路径（三路输出）**
  1. **日志产生**：各线程/模块通过 `logging` 记录日志（INFO/DEBUG/WARNING/ERROR）。
  2. **三路分发**（`logging` 配置多个 handler）：
     - **stderr**：`StreamHandler(sys.stderr)` 直接输出到标准错误流。
     - **文件**：`FileHandler(...)` 写入日志文件（v0.1 采用按时间命名的方式，每次启动创建新文件，不使用 `RotatingFileHandler`）。
     - **GUI Logs 面板**：自定义 `logging.Handler` 将格式化后的日志行写入 `log_queue`（`queue.Queue`）。
  3. **主线程消费**：主线程通过 `after()` 定时从 `log_queue` 消费日志行。
  4. **更新 UI**：主线程将日志行 append 到**右侧 Logs 面板**的 Text 控件（可滚动，可限制最大行数避免内存膨胀）。

#### 2.4.3 关键数据对象/队列

- **`state_queue`（`queue.Queue`）**
  - **用途**：跨线程传递最新状态 JSON（dict）。
  - **策略**：只保留最新一条（消费时若队列中有多条，只取最新的，丢弃旧的）。
  - **线程安全**：由 `queue.Queue` 保证。

- **`log_queue`（`queue.Queue`）**
  - **用途**：跨线程传递日志行（字符串，已格式化）。
  - **策略**：FIFO，主线程定时批量消费（避免频繁刷新 UI）。
  - **线程安全**：由 `queue.Queue` 保证。

- **`command_history`（内存列表）**
  - **用途**：存储用户发送的命令历史（时间戳 + 命令文本 + 可选发送结果）。
  - **策略**：内存列表，可限制最大条数（例如 1000 条），超出时删除最旧条目。
  - **线程安全**：仅由主线程访问，无需额外同步。

- **`latest_state`（内存变量，主线程持有）**
  - **用途**：主线程持有的最新状态对象（dict），用于 UI 渲染。
  - **策略**：每次从 `state_queue` 消费时更新；UI 刷新时读取此变量。
  - **线程安全**：仅由主线程访问，无需额外同步。

### 2.5 并发与通信模型

v0.1 采用**单进程 + 双线程**模型：**后台 IO 线程**负责 stdin 读取与 JSON 解析，**主线程 Tkinter** 负责 UI 渲染与命令发送；两者通过 `queue.Queue` 进行线程安全的数据传递。

#### 2.5.1 stdin 读取线程

- **启动方式**
  - 使用 `threading.Thread` 创建后台线程，设置为 **daemon thread**（`daemon=True`），确保主进程退出时自动终止。
  - 线程启动时机：GUI 初始化完成后、发送 `ready` 之前或之后（建议在发送 `ready` 之后启动，避免过早读取）。
- **持续读取循环**
  - 使用 `while True` 循环，持续调用 `sys.stdin.readline()`（阻塞式读取，直到收到一行或 EOF）。
  - 每读取到一行，尝试 `json.loads()` 解析；解析成功后投递到 `state_queue`。
  - **只保留最新状态策略**：投递前先清空队列（`while not state_queue.empty(): state_queue.get_nowait()`），确保队列中只有最新一条状态。
- **异常处理**
  - **EOF（stdin 关闭）**：捕获 `EOFError` 或 `readline()` 返回空字符串，记录日志并退出循环（线程自然结束）。
  - **JSON 解析失败**：捕获 `json.JSONDecodeError`，记录错误日志（包含原始行内容的前 N 个字符），丢弃该行，继续读取下一行。
  - **线程异常**：用 `try/except Exception` 包裹整个循环，捕获未预期异常并记录日志，避免线程静默崩溃。
- **优雅退出**
  - 主线程关闭窗口时，设置标志位（例如 `shutdown_flag`），IO 线程检查标志位后退出循环。
  - 或者依赖 daemon thread 特性：主进程退出时自动终止（v0.1 可接受此方式）。

#### 2.5.2 消息队列（线程安全通信）

- **`state_queue`（`queue.Queue`）**
  - **用途**：从 IO 线程向主线程传递最新状态 JSON（dict）。
  - **投递策略**：IO 线程在投递前清空队列（见 2.5.1），确保只保留最新一条。
  - **消费策略**：主线程通过 `after()` 定时消费，每次消费时只取一条（`get_nowait()`，若队列为空则跳过）。
  - **队列满处理**：理论上不会满（因为投递前清空），但若出现异常情况，`queue.Queue` 默认无界，不会阻塞。
- **`log_queue`（`queue.Queue`）**
  - **用途**：从各线程（通过 logging handler）向主线程传递格式化日志行（字符串）。
  - **投递策略**：FIFO，各线程通过自定义 `logging.Handler` 投递，不限制数量（但 GUI 显示会限制最大行数）。
  - **消费策略**：主线程通过 `after()` 定时批量消费（每次消费多条，例如最多 10 条），避免频繁刷新 UI。
  - **队列满处理**：理论上不会满（无界队列），但若出现异常堆积，可考虑丢弃旧日志（v0.1 暂不实现，后续可优化）。

#### 2.5.3 主线程 `after()` 刷新机制

- **定时刷新函数**
  - 使用 Tkinter 的 `root.after(ms, callback)` 实现定时刷新（`ms` 建议为 **100ms**，平衡响应性与性能）。
  - 在 `callback` 中消费 `state_queue` 和 `log_queue`，更新 UI，然后再次调用 `root.after(ms, callback)` 形成循环。
- **状态刷新流程**
  1. 从 `state_queue` 消费最新状态（`get_nowait()`，若为空则跳过）。
  2. 更新 `latest_state`（主线程变量）。
  3. 更新 UI 组件（State JSON Tab、分类视图、顶部状态栏）。
  4. 若状态中包含 `error` 字段，在 UI 中明显展示。
- **日志刷新流程**
  1. 从 `log_queue` 批量消费（最多 N 条，例如 10 条，避免一次刷新过多）。
  2. 将日志行 append 到右侧 Logs 面板的 Text 控件。
  3. 若 Logs 面板行数超过限制（例如 1000 行），删除最旧的行（`text.delete("1.0", "end-N lines")`）。
     - **注意**：GUI 中限制行数仅用于避免内存膨胀与 UI 卡顿；**完整的日志数据仍保存在日志文件中**（见 `### 2.6`），可通过日志文件查找历史日志。
- **线程安全保证**
  - **严格约束**：所有 Tk 组件的操作（读取/写入/更新）都必须在主线程中进行。
  - **队列作为唯一桥梁**：IO 线程与主线程之间只通过队列通信，IO 线程不得直接操作 Tk 组件。
  - **`after()` 保证主线程执行**：`after()` 的回调函数在主线程中执行，因此回调内的所有操作都是线程安全的。
- **节流策略（避免卡顿）**
  - **刷新频率限制**：`after()` 的间隔设为 100ms，避免过于频繁的 UI 更新。
  - **批量消费日志**：每次最多消费 10 条日志，避免一次刷新过多内容。
  - **状态只保留最新**：`state_queue` 只保留最新一条，避免队列堆积导致消费延迟。

### 2.6 可观测性与日志策略（stdout/stderr 分离）

- **输出通道强约束（协议安全）**
  - **stdout**：只输出两类内容：`ready` 与命令文本（每条一行、带换行并 flush）。
  - **stderr**：允许输出任何日志/调试信息/异常栈；不得向 stdout 打印日志，避免协议污染。
- **日志“三路输出”默认开启（v0.1 默认）**
  - **stderr**：作为启动期与异常期的兜底观测通道（GUI/文件尚未可用时也能产生日志）。
  - **文件日志**：默认启用，用于回溯与问题复现。
  - **GUI Logs 面板**：在 UI 右侧面板实时展示日志流，便于调试时不切换窗口。
- **落地实现建议（标准库优先）**
  - 使用 `logging` 配置多个 handler：
    - `StreamHandler(sys.stderr)`：默认日志级别 **DEBUG**。
    - `FileHandler(...)`：文件日志 handler（v0.1 不使用 `RotatingFileHandler`，因为日志文件按时间命名）。
      - **日志路径**：用户启动目录下的 `llm_slay_the_spire_log` 文件夹。
      - **日志文件命名**：`YYYY-MM-DD-HHMMSS-bot.log`（例如 `2025-12-13-143022-bot.log`）。
      - **说明**：`RotatingFileHandler` 的 `maxBytes`（单个文件最大字节数）和 `backupCount`（保留的备份文件数量）用于按大小轮转日志；v0.1 采用按时间命名的方式，每次启动创建新文件，无需 rotation。
    - 自定义 `logging.Handler`：将格式化后的日志行写入 `queue.Queue`；Tkinter 主线程用 `after()` 定时消费队列并 append 到右侧 Logs 面板的 Text 控件（保证线程安全与 UI 流畅）。
  - **注意**：GUI 与 IO 线程不得直接操作 Tk 组件；统一通过队列转发到主线程刷新。

### 2.7 配置与启动约定（被 CommunicationMod 启动）

v0.1 的 Python GUI 客户端由 `CommunicationMod` 通过 Java `ProcessBuilder` 启动，需要在 Mod 的配置文件中设置启动命令。

#### 2.7.1 CommunicationMod 配置（SpireConfig）

- **配置文件位置**：`SlayTheSpire/config/CommunicationMod.json`（或类似路径，取决于 Mod 配置约定）。
- **配置项**：`command`（外部进程启动命令）。
- **Windows 配置示例**：
  ```json
  {
    "command": "python -u \"C:\\path\\to\\slayTheSpireLlmBot\\gui.py\""
  }
  ```
  - **`python -u`**：使用 `-u` 参数禁用 Python 的 stdout/stderr 缓冲，确保 `ready` 和命令能及时发送（`flush()` 仍需要，但 `-u` 提供额外保障）。
  - **路径引号**：Windows 路径包含空格时需要用引号包裹；建议使用**绝对路径**，避免工作目录不一致导致的问题。
- **路径格式说明**：
  - Windows 路径分隔符：使用反斜杠 `\` 或正斜杠 `/`（Python 都支持）。
  - 路径中的空格：必须用引号包裹整个路径。
  - 相对路径 vs 绝对路径：**建议使用绝对路径**，因为 `CommunicationMod` 的工作目录可能与 Python 脚本所在目录不同。

#### 2.7.2 工作目录假设

- **`CommunicationMod` 的工作目录**：通常是游戏安装目录或 Mod 配置目录（具体取决于 Mod 实现）。
- **Python 进程的工作目录**：继承自 `CommunicationMod` 的启动环境，**可能与脚本所在目录不同**。
- **日志路径处理**：v0.1 的日志路径为**用户启动目录下的 `llm_slay_the_spire_log` 文件夹**，因此需要：
  1. 使用 `os.getcwd()` 获取当前工作目录（Python 进程的工作目录）。
  2. 在该目录下创建 `llm_slay_the_spire_log` 文件夹。
  3. 若需要脚本所在目录，可使用 `pathlib.Path(__file__).parent` 获取脚本目录。
- **风险点**：若工作目录不可写或权限不足，日志文件创建可能失败；需要在代码中捕获异常并降级处理（例如 fallback 到用户目录或仅使用 stderr）。

#### 2.7.3 缓冲策略（`python -u`）

- **为什么需要 `-u`**：
  - Python 默认对 stdout/stderr 进行行缓冲（交互式）或块缓冲（非交互式）。
  - 即使代码中调用 `flush()`，`-u` 也能提供额外保障，确保输出及时发送。
  - 对于 `ready` 握手和命令发送，及时性很重要。
- **实现建议**：
  - 在 `CommunicationMod` 配置中使用 `python -u`。
  - 代码中仍需要显式调用 `sys.stdout.flush()`（双重保障）。

#### 2.7.4 启动命令推荐格式（Windows）

- **推荐格式**：
  ```
  python -u "C:\absolute\path\to\gui.py"
  ```
- **注意事项**：
  - 使用**绝对路径**，避免工作目录问题。
  - 路径包含空格时用引号包裹。
  - 使用 `-u` 禁用缓冲。
  - 若 Python 不在 PATH 中，使用完整路径（例如 `C:\Python310\python.exe -u ...`）。
- **调试建议**：
  - 若启动失败，检查 `CommunicationMod` 的日志（Mod 日志位置）。
  - 可在命令行手动执行启动命令，验证 Python 脚本能否正常启动。
  - 检查工作目录权限，确保日志目录可创建。

---

## 3. 系统设计（Architecture）

### 3.1 进程边界与数据流

v0.1 的系统架构包含两个独立的进程，通过标准输入输出（stdin/stdout）进行单向数据流通信。

#### 3.1.1 进程边界

- **进程 A：CommunicationMod（父进程）**
  - **运行环境**：Java 虚拟机（JVM），作为 Slay the Spire 游戏的 Mod 运行。
  - **职责**：
    - 监听游戏状态变化，将游戏状态序列化为 JSON。
    - 通过 `ProcessBuilder` 启动并管理 Python Client 子进程。
    - 通过子进程的 **stdout** 接收命令，执行游戏操作。
    - 通过子进程的 **stdin** 发送状态 JSON。
- **进程 B：Python Client（子进程）**
  - **运行环境**：Python 3.10+ 解释器，由 CommunicationMod 启动。
  - **职责**：
    - 通过 **stdin** 接收状态 JSON，解析并在 GUI 中展示。
    - 通过 **stdout** 发送 `ready` 握手和用户输入的命令。
    - 提供 Tkinter GUI 界面，支持手动调试与命令输入。

#### 3.1.2 数据流方向

- **CommunicationMod → Python Client（状态推送）**
  - **通道**：子进程的 **stdin**（`sys.stdin`）。
  - **协议**：逐行发送 JSON 对象（每行一个完整 JSON，以换行符 `\n` 分隔）。
  - **触发时机**：游戏状态变化时（例如进入战斗、选择奖励、回合结束等）。
  - **数据格式**：JSON 对象，包含 `available_commands`、`ready_for_command`、`in_game`、`game_state`、`error` 等字段。
- **Python Client → CommunicationMod（命令发送）**
  - **通道**：子进程的 **stdout**（`sys.stdout`）。
  - **协议**：逐行发送文本命令（每行一个命令，以换行符 `\n` 分隔，发送后立即 `flush()`）。
  - **触发时机**：
    - **握手**：Python Client 启动后立即发送一次 `ready`。
    - **命令**：用户在 GUI 中输入命令并点击 Send 后发送。
  - **数据格式**：纯文本命令（例如 `START IRONCLAD 0`、`PLAY 1`、`END` 等）。

#### 3.1.3 进程生命周期

- **启动阶段**
  1. CommunicationMod 检测到需要启动外部进程（例如游戏进入主菜单或配置触发）。
  2. CommunicationMod 使用 `ProcessBuilder` 启动 Python Client（根据配置的 `command`）。
  3. Python Client 初始化 GUI 和 IO 线程。
  4. Python Client 通过 stdout 发送 `ready`（握手完成）。
- **运行阶段**
  - CommunicationMod 持续监听游戏状态，状态变化时通过 stdin 发送 JSON。
  - Python Client 持续从 stdin 读取状态，更新 GUI。
  - 用户通过 GUI 输入命令，Python Client 通过 stdout 发送命令。
  - CommunicationMod 接收命令并执行，更新游戏状态。
- **终止阶段**
  - **正常终止**：用户关闭 GUI 窗口，Python Client 进程退出；CommunicationMod 检测到子进程退出，清理资源。
  - **异常终止**：Python Client 崩溃或异常退出；CommunicationMod 检测到子进程退出，记录错误日志（若 Mod 支持）。

#### 3.1.4 协议约束（关键）

- **stdout 严格约束**：Python Client 的 stdout **只允许输出两类内容**：
  1. `ready`（握手，启动时发送一次）。
  2. 命令文本（用户输入的命令）。
  - **禁止**：任何日志、调试信息、异常栈都不允许写到 stdout，避免被 CommunicationMod 误当作命令导致协议污染。
- **stderr 用于日志**：所有日志、调试信息、异常栈都写到 stderr，CommunicationMod 不会读取 stderr（协议安全）。
- **stdin 阻塞读取**：Python Client 使用 `readline()` 阻塞式读取，直到收到一行或 EOF；EOF 表示 CommunicationMod 关闭了 stdin，Python Client 应优雅退出。

### 3.2 模块划分（建议）

v0.1 的代码组织建议按功能职责划分为以下模块，便于维护与扩展。

#### 3.2.1 模块列表

- **`transport.py`**（协议传输层）
  - **职责**：负责 stdin/stdout 的读取与发送，协议层面的 IO 操作。
  - **主要功能**：
    - `read_state_line()`：从 `sys.stdin.readline()` 读取一行状态 JSON。
    - `send_ready()`：向 `sys.stdout` 发送 `ready`（握手）。
    - `send_command(command: str)`：向 `sys.stdout` 发送命令文本（带换行并 flush）。
    - `StdinReaderThread`：后台线程类，持续读取 stdin 并投递到队列。
- **`state_store.py`**（状态存储）
  - **职责**：管理最新状态数据，提供状态访问接口。
  - **主要功能**：
    - `latest_state`：主线程持有的最新状态 dict（线程安全，仅主线程访问）。
    - `update_state(state: dict)`：更新最新状态（主线程调用）。
    - `get_state()`：获取最新状态（主线程调用）。
    - `extract_fields(state: dict)`：从状态中提取常用字段（`ready_for_command`、`in_game`、`screen_type` 等），用于分类视图展示。
- **`ui/`**（GUI 模块）
  - **职责**：Tkinter GUI 界面，包括窗口布局、组件管理、事件处理。
  - **主要模块**：
    - `ui/main_window.py`：主窗口类，负责整体布局与组件初始化。
    - `ui/state_view.py`：状态展示组件（State JSON Tab、分类视图、顶部状态栏）。
    - `ui/command_input.py`：命令输入组件（输入框、Send 按钮、Command History 列表）。
    - `ui/logs_panel.py`：右侧 Logs 面板组件。
    - `ui/command_reference.py`：命令参考 Tab 组件（内置命令文档）。
- **`command_history.py`**（命令历史）
  - **职责**：管理用户发送的命令历史。
  - **主要功能**：
    - `CommandHistory` 类：存储命令历史（时间戳 + 命令文本）。
    - `add_command(command: str, timestamp: datetime)`：添加命令到历史。
    - `get_history(limit: int)`：获取最近 N 条命令历史。
    - `clear()`：清空历史（可选功能，v0.1 可不实现）。
- **`logging_config.py`**（日志配置）
  - **职责**：配置 logging 模块，设置三路输出（stderr、文件、GUI）。
  - **主要功能**：
    - `setup_logging(log_dir: Path, log_level: int)`：配置 logging，创建三个 handler。
    - `create_file_handler(log_dir: Path)`：创建文件 handler（按时间命名）。
    - `create_gui_handler(log_queue: queue.Queue)`：创建自定义 handler，投递日志到队列。
    - `get_log_file_path(log_dir: Path)`：生成日志文件路径（`YYYY-MM-DD-HHMMSS-bot.log`）。
- **`main.py`**（入口文件）
  - **职责**：程序入口，初始化各模块，启动 GUI 主循环。
  - **主要功能**：
    - `main()`：初始化日志、创建队列、启动 IO 线程、创建 GUI、发送 `ready`、启动 Tkinter 主循环。

#### 3.2.2 模块依赖关系

```
main.py
  ├── logging_config.py (配置日志)
  ├── transport.py (创建 IO 线程)
  ├── state_store.py (状态管理)
  ├── command_history.py (命令历史)
  └── ui/
      ├── main_window.py (主窗口)
      │   ├── ui/state_view.py
      │   ├── ui/command_input.py
      │   ├── ui/logs_panel.py
      │   └── ui/command_reference.py
      └── (各 UI 组件通过队列与主线程通信)
```

#### 3.2.3 模块间通信

- **队列作为桥梁**：
  - `state_queue`：`transport.py` → `main.py` → `ui/state_view.py`
  - `log_queue`：`logging_config.py`（自定义 handler）→ `main.py` → `ui/logs_panel.py`
- **主线程统一调度**：
  - `main.py` 通过 `after()` 定时消费队列，更新 UI 组件。
  - 所有 Tk 组件操作都在主线程中进行（线程安全）。
- **数据存储**：
  - `state_store.py` 和 `command_history.py` 的数据仅由主线程访问，无需额外同步。

### 3.3 关键时序（Handshake / Loop）

v0.1 的关键时序包括**启动握手阶段**和**持续游戏循环阶段**，以下详细描述各阶段的执行顺序与关键事件。

#### 3.3.1 启动握手阶段

**时序步骤**：

1. **CommunicationMod 启动 Python Client**
   - CommunicationMod 使用 `ProcessBuilder` 执行配置的 `command`（例如 `python -u "C:\path\to\gui.py"`）。
   - Python 进程启动，`main.py` 的 `main()` 函数开始执行。

2. **Python Client 初始化**
   - 配置日志系统（`logging_config.setup_logging()`）：创建 stderr、文件、GUI 三个 handler。
   - 创建队列：`state_queue = queue.Queue()`、`log_queue = queue.Queue()`。
   - 初始化状态存储：`latest_state = None`（初始为空）。
   - 初始化命令历史：`command_history = CommandHistory()`。

3. **启动 IO 线程**
   - 创建 `StdinReaderThread`（daemon thread），启动线程。
   - IO 线程开始循环读取 stdin（此时可能还没有数据，`readline()` 阻塞等待）。

4. **创建 GUI**
   - 主线程创建 Tkinter 根窗口（`root = tk.Tk()`）。
   - 初始化 UI 组件（State JSON Tab、分类视图、Command Input、Logs 面板、Command Reference Tab）。
   - 启动 `after()` 定时刷新回调（开始定时消费队列）。

5. **发送 `ready` 握手**
   - 主线程调用 `transport.send_ready()`，向 stdout 写入 `"ready\n"` 并 `flush()`。
   - CommunicationMod 收到 `ready`，握手完成，开始发送状态 JSON。

6. **开始接收状态**
   - CommunicationMod 通过 stdin 发送第一条状态 JSON（例如主菜单状态）。
   - IO 线程的 `readline()` 返回，解析 JSON，投递到 `state_queue`。
   - 主线程的 `after()` 回调消费队列，更新 `latest_state` 和 UI。

**关键时序图**：

```mermaid
sequenceDiagram
    participant CM as CommunicationMod
    participant Main as Python Main Thread
    participant IO as IO Thread
    participant UI as Tkinter GUI

    CM->>Main: 启动 Python 进程
    Main->>Main: 配置日志、创建队列
    Main->>IO: 启动 IO 线程（daemon）
    Main->>UI: 创建 GUI 窗口
    Main->>Main: 启动 after() 定时刷新
    Main->>CM: stdout: "ready\n" (flush)
    Note over CM: 握手完成
    CM->>IO: stdin: 状态 JSON 行
    IO->>IO: 解析 JSON
    IO->>Main: 投递到 state_queue
    Main->>Main: after() 消费队列
    Main->>UI: 更新 latest_state 和 UI
```

#### 3.3.2 持续游戏循环阶段

**时序步骤**（循环执行）：

1. **CommunicationMod 发送状态**
   - 游戏状态变化（例如进入战斗、回合结束、选择奖励等）。
   - CommunicationMod 通过 stdin 发送状态 JSON 行。

2. **IO 线程接收并解析**
   - IO 线程的 `readline()` 返回新的一行 JSON。
   - 尝试 `json.loads()` 解析；若成功，清空 `state_queue`（只保留最新），投递新状态到队列。
   - 若解析失败，记录错误日志，丢弃该行，继续读取下一行。

3. **主线程消费并更新 UI**
   - 主线程的 `after()` 回调（每 100ms）从 `state_queue` 消费最新状态。
   - 更新 `latest_state`（`state_store.update_state()`）。
   - 更新 UI 组件：
     - State JSON Tab：显示原始 JSON（pretty print）。
     - 分类视图：提取并显示 `available_commands`、`ready_for_command`、`in_game`、`screen_type` 等。
     - 顶部状态栏：显示连接状态、最近状态更新时间。

4. **用户输入命令（可选）**
   - 用户在 Command Input 输入框输入命令文本。
   - 用户点击 Send 按钮（或按 Enter）。
   - 主线程获取输入框文本，调用 `transport.send_command(command)`。
   - 命令文本写入 stdout（带换行并 flush）。
   - 命令追加到 `command_history`。
   - Command History 视图更新，显示最新命令。

5. **CommunicationMod 执行命令**
   - CommunicationMod 从 stdout 读取命令，执行游戏操作。
   - 游戏状态更新，触发下一次状态 JSON 发送（回到步骤 1）。

**关键时序图**：

```mermaid
sequenceDiagram
    participant CM as CommunicationMod
    participant IO as IO Thread
    participant Main as Python Main Thread
    participant UI as Tkinter GUI
    participant User as User

    loop 持续游戏循环
        CM->>IO: stdin: 状态 JSON 行
        IO->>IO: 解析 JSON
        IO->>IO: 清空 state_queue（只保留最新）
        IO->>Main: 投递到 state_queue
        Main->>Main: after() 消费队列（100ms 定时）
        Main->>Main: 更新 latest_state
        Main->>UI: 更新 State JSON Tab
        Main->>UI: 更新分类视图
        Main->>UI: 更新顶部状态栏
        
        opt 用户输入命令
            User->>UI: 输入命令文本
            User->>UI: 点击 Send
            UI->>Main: 获取命令文本
            Main->>CM: stdout: 命令文本\n (flush)
            Main->>Main: 追加到 command_history
            Main->>UI: 更新 Command History
            CM->>CM: 执行命令，更新游戏状态
        end
    end
```

#### 3.3.3 异常与终止时序

- **JSON 解析失败**
  - IO 线程捕获 `json.JSONDecodeError`，记录错误日志（stderr + 文件 + GUI Logs 面板），丢弃该行，继续读取下一行。
- **stdin EOF（CommunicationMod 关闭 stdin）**
  - IO 线程的 `readline()` 返回空字符串，检测到 EOF，记录日志，退出循环，线程自然结束。
- **用户关闭 GUI 窗口**
  - 主线程的窗口关闭事件触发，调用 `root.destroy()`。
  - Python 进程退出（daemon IO 线程自动终止）。
  - CommunicationMod 检测到子进程退出，清理资源。

### 3.4 状态刷新与性能策略

v0.1 的性能策略以“可用且不冻结”为目标，通过状态保留策略、刷新节流、批量处理等方式避免 UI 卡顿。

#### 3.4.1 状态保留策略（只保留最新）

- **问题**：游戏状态更新频繁，若保留所有历史状态会导致内存膨胀与 UI 渲染负担。
- **策略**：只保留最新一条状态。
  - **IO 线程投递前**：在投递新状态到 `state_queue` 之前，先清空队列（`while not state_queue.empty(): state_queue.get_nowait()`），确保队列中只有最新一条。
  - **主线程消费**：主线程每次只消费一条（`get_nowait()`，若队列为空则跳过），更新 `latest_state`。
  - **UI 渲染**：UI 组件始终读取 `latest_state`，只显示最新状态。
- **优势**：内存占用恒定，不会因状态更新频繁而膨胀。

#### 3.4.2 刷新节流策略

- **`after()` 刷新频率**
  - 主线程使用 `root.after(100, callback)` 定时刷新（间隔 100ms）。
  - 100ms 的间隔平衡了响应性与性能（避免过于频繁的 UI 更新导致卡顿）。
  - 若后续发现 100ms 仍不够流畅，可调整为 50ms 或 200ms（需要实际测试）。
- **批量消费日志**
  - 主线程每次从 `log_queue` 消费时，最多消费 10 条日志（避免一次刷新过多内容导致 UI 冻结）。
  - 若队列中日志过多，分批消费（每次 10 条，下次 `after()` 继续消费）。
- **状态更新合并**
  - 若 `state_queue` 中有多条状态（理论上不应该，因为投递前已清空），主线程只消费最新一条，丢弃旧的。
  - 避免因状态更新过快导致 UI 频繁重绘。

#### 3.4.3 UI 渲染优化

- **State JSON Tab**
  - 使用 `Text` 控件的 `delete()` 和 `insert()` 更新内容（避免全量替换导致闪烁）。
  - 若 JSON 很大（例如超过 100KB），可考虑延迟渲染或分页显示（v0.1 暂不实现，后续可优化）。
- **分类视图**
  - 只更新变化的字段，避免全量重绘。
  - 使用 `Label` 或 `Text` 控件的局部更新（`config(text=...)` 或 `replace()`）。
- **Logs 面板**
  - 限制最大行数（例如 1000 行），超出时删除最旧的行（`text.delete("1.0", "end-N lines")`）。
  - 使用 `see("end")` 自动滚动到底部（显示最新日志）。
  - 注意：完整日志仍保存在文件中，GUI 限制仅用于避免内存膨胀。

#### 3.4.4 性能监控与调优（v0.1 暂不实现）

- **性能指标**：可考虑记录状态更新频率、UI 刷新耗时、队列堆积情况等（v0.1 暂不实现，后续可添加）。
- **动态调整**：根据性能指标动态调整刷新频率或批量大小（v0.1 暂不实现，后续可优化）。

### 3.5 错误处理策略

v0.1 的错误处理策略以“不崩溃、可观测、可恢复”为目标，对各类异常情况进行分类处理。

#### 3.5.1 JSON 解析失败

- **场景**：IO 线程从 stdin 读取到的一行文本无法解析为有效 JSON。
- **可能原因**：
  - CommunicationMod 发送了格式错误的 JSON。
  - 数据在传输过程中被截断或损坏。
  - 编码问题（例如非 UTF-8 字符）。
- **处理策略**：
  1. IO 线程捕获 `json.JSONDecodeError` 异常。
  2. 记录错误日志（包含原始行的前 N 个字符，例如前 200 个字符，避免日志过长）。
  3. 丢弃该行，继续读取下一行（不中断 IO 线程循环）。
  4. 在 GUI 的 Logs 面板中显示错误信息，便于用户调试。
- **恢复**：自动恢复（继续读取下一行），无需人工干预。

#### 3.5.2 stdin EOF（CommunicationMod 关闭 stdin）

- **场景**：IO 线程的 `readline()` 返回空字符串，表示 stdin 已关闭（EOF）。
- **可能原因**：
  - CommunicationMod 正常关闭了子进程的 stdin。
  - CommunicationMod 进程崩溃或异常退出。
  - 游戏进程退出。
- **处理策略**：
  1. IO 线程检测到 EOF（`readline()` 返回空字符串或抛出异常）。
  2. 记录日志（INFO 级别，说明 stdin 已关闭）。
  3. 退出 IO 线程循环，线程自然结束（daemon thread，不影响主进程退出）。
  4. 主线程的 `after()` 回调继续运行，但 `state_queue` 不再有新数据。
  5. 在 GUI 顶部状态栏显示“连接断开”或类似提示（若状态长时间未更新，可推断连接已断开）。
- **恢复**：需要 CommunicationMod 重新启动 Python Client 才能恢复连接。

#### 3.5.3 状态中的 `error` 字段

- **场景**：CommunicationMod 发送的状态 JSON 中包含 `error` 字段（表示命令执行失败或其他错误）。
- **处理策略**：
  1. 主线程在更新 `latest_state` 时，检查是否存在 `error` 字段。
  2. 若存在 `error` 字段，在 GUI 中明显展示：
     - **顶部状态栏**：显示错误图标或红色文字提示。
     - **分类视图**：在“错误”区域显示错误信息。
     - **State JSON Tab**：错误字段会自然显示在原始 JSON 中。
  3. 记录错误日志（WARNING 级别），包含错误内容。
- **恢复**：错误信息仅用于提示用户，不影响程序继续运行；用户可发送新命令继续游戏。

#### 3.5.4 协议污染防护

- **场景**：代码中意外向 stdout 输出了非协议内容（例如 `print()` 调试信息、异常栈等），被 CommunicationMod 误当作命令。
- **防护策略**：
  1. **代码审查**：严格禁止在代码中使用 `print()` 输出到 stdout（使用 `logging` 记录日志）。
  2. **运行时检查**：在 `transport.py` 中封装 stdout 写入，添加断言或日志记录，确保只输出 `ready` 和命令文本。
  3. **异常处理**：所有异常都通过 `logging.exception()` 记录到 stderr，不得打印到 stdout。
  4. **测试验证**：在开发阶段手动测试，确保 stdout 只包含协议内容。
- **恢复**：若发生协议污染，CommunicationMod 可能执行无效命令或进入异常状态；需要重启 Python Client 和游戏才能恢复。

#### 3.5.5 日志文件创建失败

- **场景**：无法在用户启动目录下创建 `llm_slay_the_spire_log` 文件夹或日志文件（权限不足、磁盘满等）。
- **处理策略**：
  1. 捕获 `OSError` 或 `PermissionError` 异常。
  2. 记录警告日志到 stderr（说明文件日志不可用）。
  3. 降级处理：仅使用 stderr 和 GUI Logs 面板（文件 handler 创建失败不影响程序运行）。
  4. 在 GUI 的 Logs 面板中显示警告信息。
- **恢复**：修复权限或磁盘空间问题后，下次启动可正常创建日志文件。

#### 3.5.6 GUI 初始化失败

- **场景**：Tkinter 初始化失败（例如显示服务器不可用、X11 转发问题等，在 Windows 上较少见）。
- **处理策略**：
  1. 捕获 `tk.TclError` 或其他 Tkinter 异常。
  2. 记录错误日志到 stderr。
  3. 尝试降级：若 GUI 不可用，可考虑无头模式（仅通过 stderr 输出日志，v0.1 暂不实现）。
  4. 若无法恢复，程序退出并返回非零退出码。
- **恢复**：需要修复显示环境问题或使用无头模式（v0.1 暂不支持）。

#### 3.5.7 队列异常（理论上不应发生）

- **场景**：`state_queue` 或 `log_queue` 出现异常（例如队列对象被意外删除、线程安全问题等）。
- **处理策略**：
  1. 使用 `queue.Queue` 的线程安全特性，避免手动同步。
  2. 在访问队列时捕获 `AttributeError` 或其他异常。
  3. 记录错误日志，程序继续运行（若队列不可用，相关功能失效，但不崩溃）。
- **恢复**：需要重启程序才能恢复（队列对象在程序启动时创建）。

---

## 4. UI 设计（对应 v0.1 原型）

### 4.1 顶部状态栏（Connection/Handshake/ready_for_command/in_game/screen_type/last_state_ts）

顶部状态栏显示关键连接与游戏状态信息，便于快速了解当前系统状态。

- **字段来源与展示规则**：
  - **Connection**：固定显示 "CONNECTED"（程序运行中即表示已连接；若检测到 stdin EOF，可显示 "DISCONNECTED"）。
  - **Handshake**：固定显示 "READY_SENT"（程序启动并发送 `ready` 后即显示；若未发送则显示 "NOT_SENT"）。
  - **ready_for_command**：从 `latest_state` 的 `ready_for_command` 字段读取（布尔值），显示为 "TRUE" 或 "FALSE"；若字段缺失，显示 "UNKNOWN"。
  - **in_game**：从 `latest_state` 的 `in_game` 字段读取（布尔值），显示为 "TRUE" 或 "FALSE"；若字段缺失，显示 "UNKNOWN"。
  - **screen_type**：从 `latest_state.game_state.screen_type` 读取（字符串），例如 "COMBAT"、"MAP"、"REWARD" 等；若字段缺失，显示 "UNKNOWN"。
  - **last_state_ts**：最近一次成功接收状态的时间戳（格式：`HH:MM:SS`），由主线程在更新 `latest_state` 时记录；若从未接收过状态，显示 "N/A"。
- **缺失字段降级展示**：
  - 若 `latest_state` 为 `None`（尚未接收任何状态），所有字段显示为 "N/A" 或 "UNKNOWN"。
  - 若字段存在于 JSON 但值为 `null`，按缺失处理。
  - 使用灰色或默认颜色显示缺失字段，与有效字段区分。
- **错误状态展示**：
  - 若 `latest_state` 包含 `error` 字段，在状态栏中显示红色错误图标或文字提示。

### 4.2 左侧 State（分类）区域：固定字段映射

左侧 State 分类区域以树状或列表形式展示状态的常用字段，便于快速查看关键信息，无需在完整 JSON 中查找。

- **top-level 字段**（直接从 `latest_state` 读取）：
  - **available_commands**：显示为列表或逗号分隔的字符串（例如 `["START", "STATE"]` 或 `START, STATE`）。
  - **ready_for_command**：显示为 "TRUE" 或 "FALSE"（布尔值）。
  - **in_game**：显示为 "TRUE" 或 "FALSE"（布尔值）。
  - **error**：若存在，显示错误信息（字符串）；若不存在，显示 "None" 或隐藏该字段。
- **game_state 常用项**（从 `latest_state.game_state` 读取，若 `game_state` 不存在则显示 "N/A"）：
  - **screen_type**：显示当前屏幕类型（字符串，例如 "COMBAT"、"MAP"、"REWARD"、"SHOP" 等）。
  - **choice_list**：若存在，显示为列表或简化的文本（例如 "3 choices" 或列出选项索引）；若不存在，显示 "None"。
- **展示方式**：
  - 使用 `ttk.Treeview` 或 `ttk.Label` + `ttk.Label` 的垂直布局。
  - 字段名与值分两列显示，字段名左对齐，值右对齐或左对齐。
  - 若字段缺失，显示 "N/A" 或灰色文字。
- **更新策略**：
  - 主线程在更新 `latest_state` 后，同步更新左侧分类视图。
  - 只更新变化的字段，避免全量重绘。

### 4.3 右侧 Tabs

右侧使用 `ttk.Notebook` 创建 Tab 容器，包含两个 Tab：**State JSON** 和 **Command Reference**。

#### 4.3.1 Tab：State JSON（原始 JSON）

- **用途**：显示最新状态的完整原始 JSON，用于调试与详细查看。
- **实现**：
  - 使用 `tk.Text` 控件（只读，`state="disabled"`）。
  - 使用 `json.dumps(state, indent=2, ensure_ascii=False)` 进行 pretty print。
- **更新策略**：
  - 主线程在更新 `latest_state` 后，清空 Text 控件内容，插入新的格式化 JSON。
  - 使用 `text.delete("1.0", "end")` 和 `text.insert("1.0", formatted_json)` 更新。
- **功能**：
  - **可滚动**：Text 控件自带滚动条（`scrollbar` + `text.config(yscrollcommand=...)`）。
  - **只显示最新一条**：每次更新时全量替换内容，不保留历史。
  - **复制功能**（可选，v0.1 可不实现）：用户可选中文本后使用系统快捷键（Ctrl+C）复制。
- **性能考虑**：若 JSON 很大（超过 100KB），更新可能较慢；v0.1 暂不优化，后续可考虑延迟渲染或分页。

#### 4.3.2 Tab：Command Reference（内置命令参考）

- **用途**：内置命令参考文档，覆盖所有可用命令的语法、索引规则与示例。
- **内容**：至少覆盖以下命令（按 v0.1 DoD 要求）：
  - **START**：`START <character> <ascension>`（例如 `START IRONCLAD 0`）
  - **PLAY**：`PLAY <card_index>`（手牌索引，1-based 或 0-based，需明确说明）
  - **END**：`END`（结束回合）
  - **CHOOSE**：`CHOOSE <choice_index>`（选择索引，需明确说明索引规则）
  - **POTION**：`POTION <potion_index>`（药水索引）
  - **PROCEED**：`PROCEED`（继续/确认）
  - **RETURN**：`RETURN`（返回）
  - **KEY**：`KEY <key>`（按键，需说明支持的按键）
  - **CLICK**：`CLICK <x> <y>`（点击坐标）
  - **WAIT**：`WAIT`（等待）
  - **STATE**：`STATE`（请求状态）
- **实现**：
  - 使用 `tk.Text` 或 `ttk.Label` + 多行文本显示。
  - 内容为静态文本（硬编码在代码中或从资源文件读取）。
  - 可考虑使用 Markdown 格式或简单文本格式，便于阅读。
- **更新策略**：内容固定，无需动态更新。

### 4.4 底部：Command Input 与 Command History

底部区域分为两部分：左侧为命令输入区，右侧为命令历史列表。

- **Command Input（左侧）**：
  - **输入框**：使用 `ttk.Entry` 或 `tk.Text`（单行，建议使用 `Entry`）。
  - **Send 按钮**：使用 `ttk.Button`，点击后获取输入框文本，调用 `transport.send_command()`，清空输入框。
  - **回车发送**：绑定 `<Return>` 事件到输入框，触发与 Send 按钮相同的逻辑。
  - **输入验证**（可选，v0.1 可不实现）：检查输入是否为空，空命令不发送。
- **Command History（右侧）**：
  - **显示方式**：使用 `tk.Listbox` 或 `tk.Text`（只读），垂直列表显示。
  - **内容格式**：每行显示一条命令，格式为 `[时间戳] 命令文本`（例如 `[12:35:01] START IRONCLAD 0`）。
  - **时间戳格式**：`HH:MM:SS`（从 `command_history` 中读取）。
  - **更新策略**：用户发送命令后，主线程将命令追加到 `command_history`，然后更新 Listbox/Text 控件（append 新行）。
  - **滚动**：自动滚动到底部（显示最新命令），支持手动滚动查看历史。
  - **限制**：可限制显示的最大条数（例如 1000 条），超出时删除最旧条目（但 `command_history` 内存列表可保留更多，仅 UI 显示限制）。
- **错误回显策略**：
  - 若状态中包含 `error` 字段，可在 Command History 中显示错误信息（例如在最近一条命令后追加错误提示）。
  - 或在顶部状态栏/分类视图中显示错误（见 4.1 和 4.2）。

### 4.5 LLM Suggestion 占位区（不接入模型）

- **用途**：预留区域，用于后续迭代接入 LLM 时显示操作建议与理由。
- **布局**：位于 GUI 底部（Command Input/History 下方），独立区域。
- **展示字段**（v0.1 仅占位，不接入真实 LLM）：
  - **Suggested action**：显示建议的操作（例如 `PLAY 1`），v0.1 显示占位文本 "(TBD)"。
  - **Reason**：显示建议的理由（例如 "这张牌伤害高，适合当前战斗"），v0.1 显示占位文本 "(TBD)"。
- **实现**：
  - 使用 `ttk.Label` 或 `tk.Text`（只读）显示文本。
  - 使用灰色或默认颜色，与有效内容区分（表示当前为占位状态）。
- **未来扩展接口**：
  - 预留函数接口（例如 `update_llm_suggestion(action: str, reason: str)`），后续接入 LLM 时可直接调用。
  - 接口由主线程调用（线程安全），更新 UI 显示。

### 4.6 右侧 Logs 面板

- **位置**：GUI 右侧独立面板，与 State JSON/Command Reference Tabs 区域并列（使用 `ttk.PanedWindow` 或 `grid` 布局实现左右分栏）。
- **实现**：
  - 使用 `tk.Text` 控件（只读，`state="disabled"`），支持滚动。
  - 主线程通过 `after()` 定时从 `log_queue` 消费日志行，append 到 Text 控件。
- **内容格式**：每行显示一条日志，格式为 `[时间戳] [级别] 消息`（例如 `[12:35:01] [INFO] State updated`）。
- **更新策略**：
  - 批量消费（每次最多 10 条），避免频繁刷新。
  - 自动滚动到底部（`text.see("end")`），显示最新日志。
  - 限制最大行数（例如 1000 行），超出时删除最旧的行（`text.delete("1.0", "end-N lines")`）。
- **注意**：完整日志仍保存在文件中，GUI 限制仅用于避免内存膨胀。

---

## 5. 任务拆解（Milestones / Task Breakdown）

### 5.1 拆解原则

v0.1 的任务拆解遵循以下原则，确保开发过程可控、可迭代、可测试：

- **小步可交付**：每个任务应尽可能小，代码变动控制在合理范围内（例如单个任务不超过 200-300 行代码），每个任务完成后都能得到一个可运行、可测试的中间版本。
- **任务有顺序**：任务按依赖关系排序，基础任务（例如日志配置、队列创建）在前，依赖任务（例如 UI 组件）在后；后续任务可以依赖前序任务的交付物。
- **允许重复工作**：后续任务在开发过程中，允许对前序任务的实现进行修改、重构或优化（例如任务 A 实现了基础 GUI，任务 B 在添加新组件时可能调整任务 A 的布局代码）。
- **验收明确**：每个任务都有明确的验收点，便于判断任务是否完成。

### 5.2 任务概览表（按顺序）

> 说明：表格为概述；每个任务的详细说明见 5.3。

| Task ID | 任务名称 | 对应 User Story（2.x） | 主要交付物 | 验收点（简述） |
|---|---|---|---|---|
| T1 | 日志配置模块 | - | `logging_config.py` | 日志三路输出（stderr、文件、GUI 队列）正常工作 |
| T2 | 协议传输层基础 | - | `transport.py`（基础功能） | 能发送 `ready`，能读取 stdin 行并解析 JSON |
| T3 | 状态存储模块 | - | `state_store.py` | 能存储和获取最新状态，能提取常用字段 |
| T4 | 基础 GUI 窗口 | - | `ui/main_window.py`（基础布局） | 能创建主窗口，基本布局框架就绪 |
| T5 | 状态接收与展示（State JSON Tab） | User Story 1 | `ui/state_view.py`（State JSON Tab） | 能实时显示最新状态的原始 JSON |
| T6 | 状态分类视图 | User Story 2 | `ui/state_view.py`（分类视图） | 左侧能显示状态的分类字段 |
| T7 | 顶部状态栏 | User Story 2 | `ui/state_view.py`（顶部状态栏） | 顶部能显示连接、握手、游戏状态等信息 |
| T8 | 命令输入与发送 | User Story 4 | `ui/command_input.py` | 能输入命令并发送到 stdout |
| T9 | 命令历史 | User Story 5 | `command_history.py` + `ui/command_input.py`（历史列表） | 能记录和显示命令历史 |
| T10 | 命令参考 Tab | User Story 3 | `ui/command_reference.py` | 能显示内置命令参考文档 |
| T11 | Logs 面板 | - | `ui/logs_panel.py` | 右侧能实时显示日志流 |
| T12 | LLM 占位区 | User Story 8 | `ui/main_window.py`（LLM 区域） | 能显示占位文本，预留接口 |
| T13 | 主入口整合 | - | `main.py` | 整合所有模块，实现完整流程 |

### 5.3 逐任务详细说明

#### T1：日志配置模块

- **目标**：实现日志系统的三路输出（stderr、文件、GUI 队列），为后续所有模块提供日志能力。
- **对应 User Story**：无（基础设施）
- **实现要点**：
  - 创建 `logging_config.py` 模块。
  - 实现 `setup_logging(log_dir: Path, log_level: int)` 函数，配置三个 handler。
  - 实现 `create_file_handler(log_dir: Path)`：创建文件 handler，日志文件命名格式 `YYYY-MM-DD-HHMMSS-bot.log`。
  - 实现自定义 `QueueHandler`：将日志行写入 `log_queue`（用于 GUI 显示）。
  - 处理日志目录创建失败的情况（降级到仅 stderr）。
- **涉及模块/文件**：`logging_config.py`
- **验收方法**：
  - 手动测试：调用 `setup_logging()`，记录几条日志，验证 stderr 有输出、文件有写入、`log_queue` 有数据。
  - 验证日志文件命名格式正确。
- **风险/注意事项**：
  - 日志目录创建可能失败（权限问题），需要捕获异常并降级处理。
  - 自定义 handler 需要正确实现 `emit()` 方法，将格式化后的日志行写入队列。

#### T2：协议传输层基础

- **目标**：实现 stdin/stdout 的基础协议功能，包括发送 `ready` 和读取状态 JSON 行。
- **对应 User Story**：无（基础设施）
- **实现要点**：
  - 创建 `transport.py` 模块。
  - 实现 `send_ready()`：向 stdout 写入 `"ready\n"` 并 `flush()`。
  - 实现 `send_command(command: str)`：向 stdout 写入命令文本（带换行）并 `flush()`。
  - 实现 `StdinReaderThread` 类（继承 `threading.Thread`，daemon=True）：
    - `run()` 方法中循环调用 `sys.stdin.readline()`。
    - 解析 JSON（`json.loads()`），捕获异常。
    - 投递到 `state_queue`（投递前清空队列，只保留最新）。
    - 处理 EOF（`readline()` 返回空字符串）。
- **涉及模块/文件**：`transport.py`
- **验收方法**：
  - 手动测试：创建简单的测试脚本，模拟 stdin 输入，验证能正确读取和解析 JSON。
  - 验证 `send_ready()` 和 `send_command()` 能正确输出到 stdout。
- **风险/注意事项**：
  - 严格禁止在 `transport.py` 中使用 `print()` 输出到 stdout（使用 `logging`）。
  - JSON 解析失败时不要中断线程循环，记录日志后继续。

#### T3：状态存储模块

- **目标**：实现状态存储与管理，提供状态访问和字段提取接口。
- **对应 User Story**：无（基础设施）
- **实现要点**：
  - 创建 `state_store.py` 模块。
  - 实现 `latest_state` 变量（主线程持有，初始为 `None`）。
  - 实现 `update_state(state: dict)`：更新 `latest_state`（主线程调用）。
  - 实现 `get_state()`：获取 `latest_state`（主线程调用）。
  - 实现 `extract_fields(state: dict)`：从状态中提取常用字段（`ready_for_command`、`in_game`、`screen_type`、`available_commands`、`error` 等），返回字典。
- **涉及模块/文件**：`state_store.py`
- **验收方法**：
  - 单元测试：创建测试状态 dict，验证 `extract_fields()` 能正确提取字段。
  - 验证 `update_state()` 和 `get_state()` 正常工作。
- **风险/注意事项**：
  - 字段提取时需要考虑字段不存在的情况（使用 `.get()` 或 `try/except`）。
  - `latest_state` 仅由主线程访问，无需额外同步。

#### T4：基础 GUI 窗口

- **目标**：创建主窗口和基本布局框架，为后续 UI 组件提供容器。
- **对应 User Story**：无（基础设施）
- **实现要点**：
  - 创建 `ui/main_window.py` 模块。
  - 实现 `MainWindow` 类，继承或封装 `tk.Tk`。
  - 创建基本布局：使用 `ttk.PanedWindow` 或 `grid` 布局管理器，划分区域（顶部、左侧、右侧、底部）。
  - 预留各区域的占位（后续任务会填充具体组件）。
- **涉及模块/文件**：`ui/main_window.py`
- **验收方法**：
  - 运行程序，验证能显示主窗口，基本布局框架可见。
- **风险/注意事项**：
  - 布局设计要考虑后续组件的添加，预留足够空间。
  - 窗口关闭事件需要处理（后续任务会添加）。

#### T5：状态接收与展示（State JSON Tab）

- **目标**：实现状态接收流程和 State JSON Tab，能实时显示最新状态的原始 JSON。
- **对应 User Story**：User Story 1（实时状态查看）
- **实现要点**：
  - 在 `main.py` 中创建队列、启动 IO 线程、实现 `after()` 刷新回调。
  - 创建 `ui/state_view.py` 模块，实现 State JSON Tab（使用 `ttk.Notebook` + `tk.Text`）。
  - 主线程定时从 `state_queue` 消费状态，更新 `latest_state`，更新 State JSON Tab（pretty print）。
  - 实现 `send_ready()` 发送握手。
- **涉及模块/文件**：`main.py`、`ui/state_view.py`、`transport.py`（使用 T2 的成果）
- **验收方法**：
  - 手动测试：模拟 stdin 输入状态 JSON，验证能在 State JSON Tab 中看到格式化后的 JSON。
  - 验证 `ready` 能正确发送。
- **风险/注意事项**：
  - 需要确保 IO 线程正确启动和运行。
  - `after()` 回调需要正确实现，形成循环。

#### T6：状态分类视图

- **目标**：实现左侧状态分类视图，显示状态的常用字段。
- **对应 User Story**：User Story 2（状态分类展示）
- **实现要点**：
  - 在 `ui/state_view.py` 中添加左侧分类视图组件（使用 `ttk.Treeview` 或 `ttk.Label`）。
  - 使用 `state_store.extract_fields()` 提取字段，更新分类视图。
  - 主线程在更新 `latest_state` 后，同步更新分类视图。
- **涉及模块/文件**：`ui/state_view.py`、`state_store.py`（使用 T3 的成果）
- **验收方法**：
  - 手动测试：接收状态后，验证左侧能显示 `available_commands`、`ready_for_command`、`in_game`、`screen_type` 等字段。
- **风险/注意事项**：
  - 字段缺失时需要显示 "N/A" 或灰色文字。
  - 只更新变化的字段，避免全量重绘。

#### T7：顶部状态栏

- **目标**：实现顶部状态栏，显示连接、握手、游戏状态等关键信息。
- **对应 User Story**：User Story 2（状态分类展示）
- **实现要点**：
  - 在 `ui/state_view.py` 中添加顶部状态栏组件（使用 `ttk.Label` 或 `ttk.Frame` + 多个 `Label`）。
  - 显示字段：Connection、Handshake、ready_for_command、in_game、screen_type、last_state_ts。
  - 主线程在更新 `latest_state` 后，同步更新顶部状态栏。
  - 实现时间戳记录（最近一次成功接收状态的时间）。
- **涉及模块/文件**：`ui/state_view.py`
- **验收方法**：
  - 手动测试：验证顶部能正确显示所有字段，字段缺失时显示 "UNKNOWN" 或 "N/A"。
- **风险/注意事项**：
  - 时间戳格式要统一（`HH:MM:SS`）。
  - 错误状态（`error` 字段）需要在状态栏中明显展示。

#### T8：命令输入与发送

- **目标**：实现命令输入框和发送功能，能输入命令并发送到 stdout。
- **对应 User Story**：User Story 4（命令输入与发送）
- **实现要点**：
  - 创建 `ui/command_input.py` 模块。
  - 实现命令输入框（`ttk.Entry`）和 Send 按钮（`ttk.Button`）。
  - 实现回车发送（绑定 `<Return>` 事件）。
  - 调用 `transport.send_command()` 发送命令。
  - 发送后清空输入框。
- **涉及模块/文件**：`ui/command_input.py`、`transport.py`（使用 T2 的成果）
- **验收方法**：
  - 手动测试：输入命令并点击 Send，验证命令能正确输出到 stdout（可用重定向验证）。
- **风险/注意事项**：
  - 确保命令文本正确发送（带换行并 flush）。
  - 空命令可以不发送（可选功能）。

#### T9：命令历史

- **目标**：实现命令历史记录和显示功能。
- **对应 User Story**：User Story 5（命令历史查看）
- **实现要点**：
  - 创建 `command_history.py` 模块，实现 `CommandHistory` 类。
  - 实现 `add_command(command: str, timestamp: datetime)` 方法。
  - 实现 `get_history(limit: int)` 方法。
  - 在 `ui/command_input.py` 中添加命令历史列表（`tk.Listbox` 或 `tk.Text`）。
  - 用户发送命令后，追加到 `command_history`，更新历史列表显示。
- **涉及模块/文件**：`command_history.py`、`ui/command_input.py`（修改 T8 的成果）
- **验收方法**：
  - 手动测试：发送多条命令，验证历史列表能正确显示（带时间戳）。
- **风险/注意事项**：
  - 时间戳格式要统一。
  - 历史列表可限制显示条数（但内存列表可保留更多）。

#### T10：命令参考 Tab

- **目标**：实现命令参考 Tab，显示内置命令文档。
- **对应 User Story**：User Story 3（命令参考文档）
- **实现要点**：
  - 创建 `ui/command_reference.py` 模块。
  - 在 `ui/state_view.py` 的 `ttk.Notebook` 中添加 Command Reference Tab。
  - 实现命令参考内容（硬编码或从资源文件读取），覆盖所有命令的语法与示例。
- **涉及模块/文件**：`ui/command_reference.py`、`ui/state_view.py`（修改 T5 的成果）
- **验收方法**：
  - 手动测试：切换到 Command Reference Tab，验证能显示所有命令的文档。
- **风险/注意事项**：
  - 命令语法要准确，索引规则要明确说明。
  - 内容为静态，无需动态更新。

#### T11：Logs 面板

- **目标**：实现右侧 Logs 面板，实时显示日志流。
- **对应 User Story**：无（基础设施）
- **实现要点**：
  - 创建 `ui/logs_panel.py` 模块。
  - 实现 Logs 面板组件（`tk.Text`，只读）。
  - 主线程定时从 `log_queue` 批量消费日志（每次最多 10 条），append 到 Text 控件。
  - 实现自动滚动到底部，限制最大行数（1000 行）。
- **涉及模块/文件**：`ui/logs_panel.py`、`main.py`（修改，添加日志消费逻辑）
- **验收方法**：
  - 手动测试：记录几条日志，验证能在 Logs 面板中看到日志输出。
- **风险/注意事项**：
  - 批量消费避免频繁刷新。
  - 限制行数避免内存膨胀。

#### T12：LLM 占位区

- **目标**：实现 LLM 建议占位区，预留未来扩展接口。
- **对应 User Story**：User Story 8（LLM 建议占位区）
- **实现要点**：
  - 在 `ui/main_window.py` 中添加 LLM 占位区域（底部独立区域）。
  - 显示占位文本："Suggested action: (TBD)"、"Reason: (TBD)"。
  - 预留函数接口 `update_llm_suggestion(action: str, reason: str)`（后续接入 LLM 时调用）。
- **涉及模块/文件**：`ui/main_window.py`（修改 T4 的成果）
- **验收方法**：
  - 手动测试：验证占位区域能显示占位文本。
- **风险/注意事项**：
  - 占位文本要明确表示当前为占位状态。
  - 接口设计要考虑后续扩展。

#### T13：主入口整合

- **目标**：整合所有模块，实现完整的启动流程和主循环。
- **对应 User Story**：所有 User Stories（整合）
- **实现要点**：
  - 创建 `main.py` 作为程序入口。
  - 实现 `main()` 函数：
    1. 配置日志（调用 `logging_config.setup_logging()`）。
    2. 创建队列（`state_queue`、`log_queue`）。
    3. 初始化状态存储和命令历史。
    4. 创建 GUI（`MainWindow`）。
    5. 启动 IO 线程（`StdinReaderThread`）。
    6. 启动 `after()` 定时刷新回调。
    7. 发送 `ready`。
    8. 启动 Tkinter 主循环（`root.mainloop()`）。
  - 处理窗口关闭事件（清理资源）。
- **涉及模块/文件**：`main.py`（整合所有模块）
- **验收方法**：
  - 端到端测试：由 CommunicationMod 启动，验证完整流程（握手、接收状态、发送命令、显示历史）。
  - 验证所有功能正常工作。
- **风险/注意事项**：
  - 确保所有模块正确初始化。
  - 窗口关闭时要正确清理资源（daemon 线程会自动终止）。

---

## 6. 验收与测试计划（对齐 Definition of Done）

### 6.1 启动与握手验证（对应 DoD 1）

**验收标准**：
- Python 程序可被 `CommunicationMod` 作为外部进程启动（无需改动 Mod）。
- 程序启动后会自动向 stdout 发送一次 `ready`（含换行，并 flush）。

**测试方法**：
1. **启动测试**：
   - 在 `CommunicationMod` 配置中设置启动命令（例如 `python -u "C:\path\to\gui.py"`）。
   - 启动游戏并触发 Mod 启动外部进程。
   - 验证 Python 进程能正常启动，GUI 窗口能显示。
2. **握手测试**：
   - 使用重定向捕获 stdout（例如 `python -u gui.py > output.txt`）。
   - 验证 `output.txt` 中包含 `ready\n`（或使用进程监控工具验证）。
   - 验证 `ready` 发送后 CommunicationMod 能正常接收并开始发送状态。

**验收通过条件**：
- ✅ 程序能被 CommunicationMod 成功启动。
- ✅ stdout 中能捕获到 `ready\n`。

### 6.2 状态接收与展示验证（对应 DoD 2）

**验收标准**：
- 程序能够持续从 stdin 按行读取状态，并在 GUI 中显示**最新一条**状态的原始 JSON（可滚动）。
- GUI 顶部能显示基本连接信息（至少包含：`ready_for_command`、`in_game`、最近状态更新时间；若能解析到 `screen_type` 也一并展示）。

**测试方法**：
1. **状态接收测试**：
   - 由 CommunicationMod 启动程序，游戏进入不同状态（主菜单、战斗、奖励选择等）。
   - 验证程序能持续接收状态 JSON，不会崩溃或卡死。
2. **State JSON Tab 测试**：
   - 验证 State JSON Tab 能显示最新状态的原始 JSON（格式化后）。
   - 验证 JSON 内容可滚动（若内容较长）。
   - 验证只显示最新一条状态（旧状态被替换）。
3. **顶部状态栏测试**：
   - 验证顶部状态栏能显示 `ready_for_command`、`in_game`、`screen_type`（若存在）、`last_state_ts`。
   - 验证字段缺失时显示 "UNKNOWN" 或 "N/A"。
   - 验证时间戳格式正确（`HH:MM:SS`）。

**验收通过条件**：
- ✅ 能持续接收状态，State JSON Tab 能实时更新。
- ✅ 顶部状态栏能显示所有必需字段。

### 6.3 状态分类视图验证（对应 DoD 3）

**验收标准**：
- GUI 左侧存在“State（分类）”区域，至少能固定展示：
  - top-level：`available_commands` / `ready_for_command` / `in_game` / `error`
  - game_state 常用项：`screen_type` / `choice_list`（当存在时）

**测试方法**：
1. **分类视图显示测试**：
   - 接收不同状态（主菜单、战斗、奖励选择等）。
   - 验证左侧分类视图能正确显示所有必需字段。
   - 验证字段值正确（例如 `available_commands` 显示为列表或字符串）。
2. **字段缺失处理测试**：
   - 接收缺少某些字段的状态 JSON。
   - 验证缺失字段显示为 "N/A" 或灰色文字。
3. **字段更新测试**：
   - 接收状态变化（例如从主菜单进入战斗）。
   - 验证分类视图能实时更新，显示最新字段值。

**验收通过条件**：
- ✅ 左侧分类视图能显示所有必需字段。
- ✅ 字段缺失时正确降级显示。

### 6.4 Tabs 验证（对应 DoD 4）

**验收标准**：
- GUI 的详情区域至少包含两个 Tab：**State JSON** 与 **Command Reference**。
- Command Reference Tab 至少包含本文档中列出的命令集合的语法与示例（`START/PLAY/END/CHOOSE/POTION/PROCEED/RETURN/KEY/CLICK/WAIT/STATE`）。

**测试方法**：
1. **Tab 切换测试**：
   - 验证能切换到 State JSON Tab 和 Command Reference Tab。
   - 验证 Tab 内容正确显示。
2. **Command Reference 内容测试**：
   - 验证 Command Reference Tab 包含所有命令的语法与示例。
   - 验证命令语法准确，索引规则明确说明。

**验收通过条件**：
- ✅ 两个 Tab 都能正常显示和切换。
- ✅ Command Reference 包含所有必需命令的文档。

### 6.5 命令输入与发送验证（对应 DoD 5）

**验收标准**：
- GUI 存在命令输入框与 Send 按钮；点击 Send 会将命令原文输出到 stdout（带换行并 flush）。
- 发送后命令会进入“命令历史”列表。

**测试方法**：
1. **命令输入测试**：
   - 在命令输入框中输入命令（例如 `START IRONCLAD 0`）。
   - 点击 Send 按钮，验证命令能发送。
   - 验证回车键也能触发发送。
2. **stdout 输出测试**：
   - 使用重定向捕获 stdout，验证命令文本正确输出（带换行）。
   - 验证命令被 CommunicationMod 正确接收并执行。
3. **命令历史测试**：
   - 发送多条命令，验证命令历史列表能正确显示。
   - 验证历史包含时间戳和命令文本。

**验收通过条件**：
- ✅ 命令能正确发送到 stdout。
- ✅ 命令历史能正确记录和显示。

### 6.6 命令历史查看验证（对应 DoD 6）

**验收标准**：
- GUI 显示命令历史列表，至少包含：时间戳 + 命令文本。
- 若后续状态中出现 `error` 字段，GUI 能在状态显示区域看到该错误信息。

**测试方法**：
1. **历史列表显示测试**：
   - 发送多条命令，验证历史列表能正确显示所有命令。
   - 验证时间戳格式正确（`HH:MM:SS`）。
   - 验证历史列表可滚动。
2. **错误显示测试**：
   - 发送无效命令（例如 `INVALID_COMMAND`），触发 CommunicationMod 返回 `error` 字段。
   - 验证 GUI 能在状态显示区域（顶部状态栏、分类视图、State JSON Tab）看到错误信息。

**验收通过条件**：
- ✅ 命令历史能正确显示时间戳和命令文本。
- ✅ 错误信息能在 GUI 中明显展示。

### 6.7 LLM 建议占位区验证（对应 DoD 7）

**验收标准**：
- GUI 存在一个独立区域用于展示“Suggested action / Reason”的占位文本（不要求接入任何 LLM）。

**测试方法**：
1. **占位区显示测试**：
   - 验证 GUI 底部存在 LLM 建议占位区域。
   - 验证占位文本正确显示（"Suggested action: (TBD)"、"Reason: (TBD)"）。
   - 验证占位文本使用灰色或默认颜色，与有效内容区分。

**验收通过条件**：
- ✅ LLM 占位区域存在并显示占位文本。

### 6.8 回归清单（防协议污染 / UI 不冻结）

**关键回归测试**（确保核心功能不被破坏）：

1. **协议污染防护**：
   - ✅ 验证所有日志都输出到 stderr，stdout 只包含 `ready` 和命令文本。
   - ✅ 验证异常栈不会输出到 stdout。
   - ✅ 验证调试信息不会输出到 stdout。
2. **UI 不冻结**：
   - ✅ 验证接收大量状态更新时，UI 不会冻结或卡顿。
   - ✅ 验证接收大量日志时，Logs 面板不会冻结。
   - ✅ 验证大 JSON 渲染时，UI 响应正常。
3. **线程安全**：
   - ✅ 验证所有 Tk 组件操作都在主线程中进行。
   - ✅ 验证队列正确传递数据，无数据丢失或竞争条件。
4. **错误处理**：
   - ✅ 验证 JSON 解析失败时程序不崩溃，继续运行。
   - ✅ 验证 stdin EOF 时程序能优雅退出。
   - ✅ 验证日志文件创建失败时程序仍能运行（降级到仅 stderr）。

**验收通过条件**：
- ✅ 所有回归测试项通过。

---

## 7. 风险与开放问题（Risks / Open Questions）

### 7.1 风险与应对

#### 7.1.1 外部进程启动配置不确定

- **风险描述**：`CommunicationMod` 通过配置里的 `command=...` 启动外部进程；不同系统/安装方式下 Python 可执行文件路径、工作目录、引号转义规则可能导致启动失败。
- **应对策略**：
  - 在文档中明确推荐启动命令格式（见 `### 2.7`）：使用绝对路径、引号包裹、`python -u`。
  - 提供启动命令示例和排障指南。
  - 在代码中添加启动日志（stderr），便于诊断启动问题。
  - 若启动失败，CommunicationMod 会记录错误日志（需查看 Mod 日志）。

#### 7.1.2 跨平台路径/环境差异

- **风险描述**：如果游戏运行在 Windows，而开发环境在 WSL/Linux，`command` 所在环境与路径语义可能不同，需明确“由谁启动、在哪个 OS 上启动”。
- **应对策略**：
  - **已确认**：v0.1 明确运行环境为 Windows（见 `### 1.2`），Python GUI 进程由 Windows 端的 CommunicationMod 启动。
  - 文档中明确说明运行环境假设，避免跨平台混淆。
  - 若后续需要支持 Linux，可单独处理。

#### 7.1.3 stdin/stdout 混杂输出（协议污染）

- **风险描述**：任何写到 stdout 的调试日志都会被 `CommunicationMod` 当作命令读取，导致协议污染；需要严格区分 stdout（只发命令/ready）与 stderr（打日志）。
- **应对策略**：
  - **代码审查**：严格禁止在代码中使用 `print()` 输出到 stdout（使用 `logging` 记录日志）。
  - **运行时检查**：在 `transport.py` 中封装 stdout 写入，添加断言或日志记录，确保只输出 `ready` 和命令文本。
  - **异常处理**：所有异常都通过 `logging.exception()` 记录到 stderr，不得打印到 stdout。
  - **测试验证**：在开发阶段手动测试，确保 stdout 只包含协议内容（见 `### 6.8 回归清单`）。

#### 7.1.4 JSON 体量与刷新频率

- **风险描述**：状态 JSON 可能较大且更新频繁，若 GUI 每次全量渲染会卡顿；需要控制刷新策略（本迭代至少保证“可用”，性能优化可后置）。
- **应对策略**：
  - **刷新节流**：使用 `after(100ms)` 定时刷新，避免过于频繁的 UI 更新（见 `### 3.4`）。
  - **只保留最新状态**：`state_queue` 只保留最新一条，避免队列堆积（见 `### 3.4.1`）。
  - **批量消费日志**：每次最多消费 10 条日志，避免一次刷新过多内容。
  - **v0.1 目标**：保证“可用且不冻结”，高阶优化（增量渲染、更复杂的节流策略）后置。

#### 7.1.5 索引与命令语义易误用

- **风险描述**：例如 `PLAY` 的手牌索引规则与 `CHOOSE` 的索引规则不同（1-based/0-based 混用），容易造成越界或无效命令。
- **应对策略**：
  - **命令参考文档**：在 Command Reference Tab 中明确说明每个命令的索引规则（见 `### 4.3.2`）。
  - **错误提示**：若状态中包含 `error` 字段，GUI 中明显展示错误信息，便于用户发现并纠正。
  - **后续优化**：可考虑在命令输入时添加验证或提示（v0.1 暂不实现）。

#### 7.1.6 日志文件创建失败

- **风险描述**：无法在用户启动目录下创建 `llm_slay_the_spire_log` 文件夹或日志文件（权限不足、磁盘满等）。
- **应对策略**：
  - **降级处理**：捕获异常，降级到仅使用 stderr 和 GUI Logs 面板（见 `### 3.5.5`）。
  - **错误提示**：在 GUI 的 Logs 面板中显示警告信息。
  - **不影响运行**：文件 handler 创建失败不影响程序运行。

#### 7.1.7 GUI 初始化失败

- **风险描述**：Tkinter 初始化失败（例如显示服务器不可用、X11 转发问题等，在 Windows 上较少见）。
- **应对策略**：
  - **异常处理**：捕获 `tk.TclError` 或其他 Tkinter 异常，记录错误日志到 stderr。
  - **降级模式**：若 GUI 不可用，可考虑无头模式（仅通过 stderr 输出日志，v0.1 暂不实现）。
  - **程序退出**：若无法恢复，程序退出并返回非零退出码。

### 7.2 待决问题（已确认 vs 未确认）

#### 7.2.1 已确认的问题

以下问题在文档编写过程中已确认，并在文档中明确说明：

1. **运行环境确认**（✅ 已确认）
   - **结论**：Slay the Spire + `CommunicationMod` 运行在 **Windows**；Python GUI 进程由 **Windows 端的 CommunicationMod** 启动（同机同系统）。
   - **文档位置**：`### 1.2 关键约束与假设`

2. **启动命令约定**（✅ 已确认）
   - **结论**：使用 `python -u "绝对路径"`（禁缓冲），使用绝对路径，路径包含空格时用引号包裹。
   - **文档位置**：`### 2.7 配置与启动约定`

3. **最低可用 UI 细节**（✅ 已确认）
   - **结论**：State 分类视图采用“固定字段展示”为主（v0.1 不实现自定义字段功能）。
   - **文档位置**：`### 4.2 左侧 State（分类）区域`

4. **日志策略**（✅ 已确认）
   - **结论**：默认启用文件日志（按时间命名），GUI 中提供右侧 Logs 面板，默认日志级别 DEBUG。
   - **文档位置**：`### 2.6 可观测性与日志策略`

5. **GUI Logs 位置**（✅ 已确认）
   - **结论**：Logs 面板位于右侧独立面板，与 State JSON/Command Reference Tabs 区域并列。
   - **文档位置**：`### 4.6 右侧 Logs 面板`

#### 7.2.2 未确认的问题（v0.1 暂不处理，后续迭代考虑）

以下问题在 v0.1 中暂不处理，可作为后续迭代的优化方向：

1. **性能优化策略**
   - 若状态 JSON 很大（超过 100KB），是否需要延迟渲染或分页显示？
   - 若状态更新频率很高（例如每秒 10+ 次），是否需要更复杂的节流策略？
   - **v0.1 决策**：暂不实现，先保证“可用且不冻结”，后续根据实际性能表现再优化。

2. **命令输入验证**
   - 是否需要在命令输入时添加语法验证或索引范围检查？
   - 是否需要在输入时提供命令补全或提示？
   - **v0.1 决策**：暂不实现，用户参考 Command Reference Tab 手动输入。

3. **日志文件管理**
   - 是否需要自动清理旧日志文件（例如保留最近 N 天的日志）？
   - 是否需要日志文件大小限制（虽然按时间命名，但单个文件可能很大）？
   - **v0.1 决策**：暂不实现，按时间命名已足够，后续可根据实际使用情况再优化。

4. **无头模式支持**
   - 若 GUI 初始化失败，是否需要支持无头模式（仅通过 stderr 输出日志）？
   - **v0.1 决策**：暂不实现，Windows 环境下 GUI 初始化失败概率较低。

5. **跨平台支持**
   - 是否需要支持 Linux/macOS？
   - **v0.1 决策**：暂不支持，明确仅支持 Windows，后续可根据需求再扩展。


