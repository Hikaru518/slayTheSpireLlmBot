# SlayTheSpireAI 项目回顾

This is a summary of refernce project Slay The Spire. Project Link: https://github.com/AdrianNO1/SlayTheSpireAI 

## 1. 项目概述
### 1.1 项目背景与目标

SlayTheSpireAI 是一个基于大语言模型（LLM）的自动化游戏智能体项目，旨在实现《杀戮尖塔》（Slay the Spire）这款策略卡牌游戏的自主游玩。项目的核心目标是通过自然语言处理和提示工程技术，让AI能够理解复杂的游戏状态并做出合理的决策。

项目的主要特点包括：
- **实时交互**：通过游戏Mod（Communication Mod）实现与《杀戮尖塔》的实时数据交换
- **基于LLM的决策**：利用GPT-4或Claude等大语言模型作为决策引擎，而非传统的游戏AI算法
- **全场景覆盖**：支持战斗、地图导航、商店购物、事件处理、休息点选择等所有游戏场景
- **结构化知识库**：内置完整的游戏领域知识（卡牌、遗物、状态效果、药水）

该项目展示了如何将现代大语言模型应用于复杂的游戏环境，为游戏AI研究提供了一个有趣的案例。

### 1.2 技术栈与架构概览

**核心技术栈：**
- **编程语言**：Python 3.8+
- **AI引擎**：OpenAI GPT-4 / Anthropic Claude API
- **用户界面**：Tkinter（Python标准GUI库）
- **数据格式**：JSON（游戏状态和知识库存储）
- **通信协议**：标准输入输出（stdin/stdout）与游戏Mod交互
- **数据处理**：正则表达式（动作解析）、JSON解析

**系统架构：**
项目采用模块化设计，主要包含以下组件：

1. **主控模块（main.py）**：
   - 负责与游戏Mod的通信（读取游戏状态、发送动作命令）
   - 提供图形用户界面（Tkinter）用于监控和控制
   - 管理主循环和异常处理

2. **AI决策模块（gamestatetooutput.py）**：
   - 核心决策逻辑，包含`gamestate_to_output()`函数
   - 游戏状态解析和场景分类
   - 提示词构建和LLM调用
   - 动作命令生成和解析

3. **知识库模块（data/目录）**：
   - `cardlist.json`：所有卡牌的效果描述
   - `reliclist.json`：所有遗物的效果描述
   - `powerlist.json`：所有状态效果（如力量、敏捷等）的描述
   - `potionlist.json`：所有药水的效果描述
   - 对应的`.py`处理器文件用于数据转换

4. **日志系统**：
   - 自动保存游戏状态日志到`logs/`目录
   - 时间戳命名，便于回放和分析

**架构特点：**
- **松耦合设计**：UI、AI逻辑、游戏知识分离，便于维护和扩展
- **基于事件的通信**：通过标准输入输出实现进程间通信
- **可配置AI模型**：支持切换不同的LLM提供商（OpenAI或Anthropic）
- **实时可视化**：GUI显示游戏状态和AI决策过程

## 2. 项目工作原理与数据流

### 2.1 整体工作流程

SlayTheSpireAI 的工作流程是一个典型的感知-决策-执行循环，具体步骤如下：

```mermaid
graph TD
    A[游戏状态更新] --> B[Communication Mod<br>发送JSON到stdin]
    B --> C[main.py读取游戏状态]
    C --> D[gamestate_to_output处理]
    D --> E{场景分类}
    E -->|战斗场景| F[构建战斗提示词]
    E -->|地图选择| G[构建地图提示词]
    E -->|商店场景| H[构建商店提示词]
    E -->|其他场景| I[构建对应提示词]
    F --> J[调用LLM GPT/Claude]
    G --> J
    H --> J
    I --> J
    J --> K[解析LLM响应<br>提取动作命令]
    K --> L[转换为游戏指令]
    L --> M[通过stdout发送给游戏]
    M --> N[游戏执行动作]
    N --> O[游戏状态更新]
    O --> A

    P[Tkinter UI] --> Q[实时显示状态和决策]
    Q --> R[用户监控与控制]
```

**关键循环说明：**
1. **感知阶段**：游戏通过Communication Mod将当前游戏状态以JSON格式发送到AI进程的标准输入（stdin）
2. **决策阶段**：AI解析JSON状态，根据当前屏幕类型构建相应的提示词，调用大语言模型生成决策
3. **执行阶段**：从LLM响应中提取动作命令，转换为游戏可执行的指令格式，通过标准输出（stdout）发送回游戏
4. **反馈阶段**：游戏执行动作后更新状态，开始新一轮循环

**并发处理**：
- 主循环在独立线程中运行，避免阻塞UI
- UI线程实时显示游戏状态和AI决策过程
- 支持自动执行和手动控制两种模式

### 2.2 游戏状态获取机制

**数据来源**：
游戏状态通过 Slay the Spire 的 **Communication Mod** 获取。该Mod与游戏内部状态系统集成，能够实时捕获并输出完整的游戏状态信息。

**状态更新触发**：
- 游戏每帧更新时（如果状态发生变化）
- 玩家执行动作后
- 进入新场景时
- AI请求决策时

**状态数据结构**：
游戏状态JSON包含以下核心字段：

| 字段名 | 类型 | 描述 |
|--------|------|------|
| `in_game` | boolean | 是否在游戏中（非主菜单状态） |
| `screen_type` | string | 当前屏幕类型（COMBAT, MAP, SHOP_SCREEN等） |
| `combat_state` | object | 战斗状态（仅当`screen_type`为COMBAT时存在） |
| `choice_list` | array | 当前可选择的选项列表 |
| `class` | string | 玩家职业（IRONCLAD, SILENT, DEFECT, WATCHER） |
| `current_hp`, `max_hp` | number | 当前生命值和最大生命值 |
| `gold` | number | 当前金币数量 |
| `floor`, `act` | number | 当前楼层和章节 |
| `potions` | array | 药水槽状态 |
| `relics` | array | 已获得的遗物列表 |
| `deck` | array | 卡组构成（非战斗状态） |
| `screen_state` | object | 屏幕特定状态信息 |

**战斗状态详细结构**（`combat_state`字段）：
- `player`：玩家状态（能量、生命值、状态效果等）
- `monsters`：敌人数组（名称、生命值、护甲、意图、状态效果等）
- `hand`：手牌列表
- `draw_pile`：抽牌堆
- `discard_pile`：弃牌堆
- `exhaust_pile`：消耗牌堆

### 2.3 通信协议与数据格式

**通信通道**：
- **标准输入（stdin）**：从游戏接收状态更新
- **标准输出（stdout）**：向游戏发送动作命令

**数据格式规范**：
1. **游戏状态格式**：
   ```json
   {
     "in_game": true,
     "screen_type": "COMBAT",
     "combat_state": {
       "player": {
         "energy": 3,
         "current_hp": 72,
         "max_hp": 72,
         "block": 0,
         "powers": [...]
       },
       "monsters": [...],
       "hand": [...],
       "draw_pile": [...],
       "discard_pile": [...]
     },
     "choice_list": ["end", "play"],
     "class": "IRONCLAD",
     "current_hp": 72,
     "max_hp": 72,
     "gold": 123,
     "floor": 12,
     "act": 1,
     "potions": [...],
     "relics": [...],
     "screen_state": {...}
   }
   ```

2. **动作命令格式**：
   - `play {card_name} {target_index}`：播放卡牌（例如：`play Strike 0`）
   - `choose {option_index}`：选择选项（例如：`choose 1`）
   - `end`：结束回合
   - `buy {item_name}`：购买物品
   - `potion {use/discard} {slot_index} [target_index]`：使用/丢弃药水
   - `skip`：跳过奖励
   - `proceed`：继续前进
   - `confirm`：确认选择

**错误处理机制**：
- JSON解析失败时记录错误日志
- 未知游戏状态类型时输出调试信息
- 无效动作命令时跳过执行并警告

### 2.4 动作执行与反馈循环

**动作执行流程**：
1. **命令生成**：`gamestate_to_output()`函数生成原始命令列表
2. **命令转换**：`main.py`中的`do_action()`方法将逻辑命令转换为游戏识别的格式
   - 例如：将`play Strike 0`转换为`play 1 0`（其中1是手牌中"Strike"的索引）
3. **命令发送**：通过`print()`和`sys.stdout.flush()`确保命令立即发送
4. **游戏执行**：Communication Mod接收命令并转发给游戏引擎执行

**反馈机制**：
1. **即时反馈**：游戏执行动作后立即更新状态，通过下一轮状态JSON反馈结果
2. **状态验证**：AI在发送命令前会验证动作的合法性（如卡牌是否在手牌中、能量是否足够等）
3. **错误恢复**：当检测到无效命令时，AI会跳过该命令并尝试其他可行动作

**队列管理系统**：
- `queued_commands`列表存储待执行的动作序列
- 支持批量动作执行（如一次购买多个物品）
- 自动排序和优化命令顺序（如战斗中的卡牌播放顺序）

**特殊场景处理**：
- **连续选择场景**（如卡牌升级、遗物选择）：使用`keep_messages`标志保持对话历史
- **需要确认的场景**（如商店购买）：自动添加`confirm`命令
- **战斗奖励场景**：自动处理多个奖励的选择顺序

**性能考虑**：
- 减少LLM调用频率，通过缓存和历史记录优化
- 异步处理避免阻塞UI响应
- 日志记录便于性能分析和调试

## 3. AI 策略分析
### 3.1 决策核心：大语言模型提示工程

SlayTheSpireAI 的核心策略是**基于大语言模型（LLM）的提示工程**，而非传统的游戏AI算法（如决策树、强化学习等）。这种方法将复杂的游戏决策问题转化为自然语言理解和生成任务。

**提示工程架构：**
```
游戏状态JSON
    ↓
状态解析与特征提取
    ↓
场景分类（战斗/地图/商店/事件等）
    ↓
提示词模板选择与填充
    ↓
添加领域知识（卡牌/遗物/效果描述）
    ↓
构建完整提示词 + 系统指令
    ↓
调用LLM（GPT-4/Claude）
    ↓
解析响应，提取动作命令
```

**系统指令设计：**
每个提示词都包含明确的系统指令，例如：
- "You are currently playing Slay the Spire as the {职业}..."
- "Cards have their energy cost in parenthesis next to them."
- "Only use curly brackets when you perform an action."
- "Reflect a little bit first on the current situation..."

**提示词关键要素：**
1. **上下文信息**：当前生命值、金币、楼层、章节等
2. **资源状态**：药水、遗物、卡组构成
3. **场景特定信息**：战斗中的敌人状态、手牌、能量；商店中的商品列表等
4. **行动约束**：能量限制、手牌限制、目标选择规则
5. **反思要求**：要求AI先反思当前形势再做出决策

**LLM配置参数：**
- **模型**：GPT-4o 或 Claude 3.5 Sonnet（可通过`model`变量切换）
- **温度（temperature）**：0（确保决策的确定性和可重复性）
- **最大令牌数（max_tokens）**：2000（足够处理复杂决策）
- **消息历史**：部分场景保持对话历史（`keep_messages`标志）

### 3.2 场景分类与处理逻辑

`gamestatetooutput.py`中的`gamestate_to_output()`函数根据`screen_type`字段将游戏状态分为11类主要场景：

| 场景类型 | 处理逻辑 | 关键特性 |
|----------|----------|----------|
| **COMBAT**（战斗） | 构建详细战斗提示词，包含敌人信息、手牌、能量、状态效果等 | 支持卡牌播放、目标选择、药水使用、结束回合 |
| **MAP**（地图选择） | 显示可到达节点和符号含义，让AI选择前进方向 | 考虑节点类型（普通敌人、精英、商店、休息点等） |
| **EVENT**（事件） | 显示事件文本和选项，让AI基于事件内容做选择 | 支持多步骤事件处理 |
| **REST**（休息点） | 提供休息、锻炉、遗物交互等选项 | 根据生命值和需求做决策 |
| **SHOP_SCREEN**（商店） | 显示商品列表和价格，支持购买、移除卡牌、丢弃药水 | 考虑金币限制和库存空间 |
| **CARD_REWARD**（卡牌奖励） | 显示可选卡牌列表，支持跳过 | 评估卡牌与当前卡组的协同性 |
| **COMBAT_REWARD**（战斗奖励） | 显示多种奖励（卡牌、遗物、药水、金币），可多选 | 免费奖励，只需考虑是否有害 |
| **BOSS_REWARD**（Boss奖励） | 显示Boss遗物选择，支持跳过 | 只能选择一个，慎重决策 |
| **HAND_SELECT**（手牌选择） | 从手牌中选择特定卡牌 | 通常作为其他事件的后续步骤 |
| **GRID**（网格选择） | 特殊事件中的网格选择，如卡牌升级 | 支持升级预览 |
| **CHEST**（宝箱） | 简单的宝箱打开操作 | 通常自动选择打开 |

**场景处理流程：**
1. **状态验证**：检查`in_game`标志和必需字段
2. **场景识别**：根据`screen_type`进入对应处理分支
3. **数据提取**：从游戏状态中提取场景特定信息
4. **提示构建**：使用模板填充生成完整提示词
5. **特殊处理**：处理边界情况（如单一选项时自动选择）

**智能简化规则：**
- 当`choice_list`长度为1时，自动选择唯一选项
- 地图节点符号映射为可读描述（M→普通敌人，E→精英敌人等）
- 自动处理确认步骤（`requires_confirm`标志）
- 保持对话历史用于多步骤决策（`keep_messages`标志）

### 3.3 动作生成与解析机制

**动作生成流程：**
```
LLM响应文本
    ↓
正则表达式提取 {action arg1 arg2 ...} 格式
    ↓
动作分类（play/choose/end/buy/potion/skip等）
    ↓
参数验证与转换
    ↓
生成游戏命令列表
    ↓
命令排序与优化
    ↓
添加必要辅助命令（confirm/leave/proceed等）
```

**动作类型详解：**

1. **`play`（播放卡牌）**：
   - 格式：`{play card_name target_index}`
   - 处理：验证卡牌是否在手牌中，目标是否有效
   - 转换：`play Strike 0` → `play 1 0`（1为手牌索引）

2. **`choose`（选择选项）**：
   - 格式：`{choose option_index}`
   - 处理：验证选项索引在`choice_list`范围内
   - 特殊情况：商店购买时自动更新金币和商品列表

3. **`buy`（购买物品）**：
   - 格式：`{buy item_name}`
   - 处理：验证物品在商店中且金币足够
   - 特殊：卡牌移除需要额外步骤（`choose purge` + 选择卡牌）

4. **`potion`（药水操作）**：
   - 格式：`{potion use/discard slot_index [target_index]}`
   - 处理：验证药水槽位有效，目标索引有效

5. **`end`（结束回合）**：
   - 格式：`{end}`
   - 处理：直接转换为游戏命令

6. **`skip`（跳过奖励）**：
   - 格式：`{skip}`
   - 处理：转换为`skip` + `proceed`命令序列

**命令解析核心技术：**
- **正则表达式**：`re.findall(r"\{(.*?)\}", response)` 提取动作块
- **字符串分割**：`action = match.split()[0]` 获取动作类型
- **参数验证**：检查卡牌在手牌中、选项在列表中、物品在商店中等
- **错误处理**：无效动作输出调试信息并跳过

**命令优化策略：**
1. **排序优化**：非战斗和非商店场景按选择索引排序
2. **索引调整**：战斗奖励场景动态调整选择索引
3. **批量处理**：支持一次发送多个动作命令
4. **自动完成**：自动添加`confirm`、`leave`、`proceed`等辅助命令

### 3.4 提示词设计与场景分析

**提示词架构模式：**
SlayTheSpireAI 采用**分层提示词设计**，每个场景的提示词由以下部分组成：
1. **系统指令层**：固定指令，定义AI角色和基本规则
2. **状态信息层**：动态填充的游戏状态（生命值、金币、楼层等）
3. **场景特定层**：根据当前屏幕类型添加的专用信息
4. **行动指令层**：明确的操作指南和格式要求
5. **反思要求层**：要求AI先反思再行动的心理学设计

**核心场景提示词分析：**

#### 3.4.1 战斗场景（COMBAT）提示词

**结构分析：**
```text
[系统指令] You are currently playing Slay the Spire as the {职业}...
[状态信息] Current HP: {生命值}, Max HP: {最大生命值}, Gold: {金币}, Floor: {楼层}, Act: {章节}
[资源信息] Potions: {药水列表}, Relics: {遗物列表}
[卡牌知识] Card descriptions: {卡牌效果描述}
[牌堆状态] Draw pile: {抽牌堆}, Discard pile: {弃牌堆}
[手牌信息] Your hand: {手牌列表}
[能量状态] Energy: {当前能量}
[玩家状态] Your Powers/Effects: {状态效果}
[敌人信息] Enemies: {敌人详细状态}
[行动指南] 详细的操作说明（如何播放卡牌、使用药水、结束回合等）
[反思要求] Reflect first on the current and what you should do...
[格式警告] VERY IMPORTANT!!! Do NOT use curly brackets anywhere else except when you are performing an action.
```

**关键特点：**
- **完整性**：提供战斗所需的所有信息
- **结构化**：按逻辑顺序组织信息，便于AI理解
- **操作指导**：详细说明每种动作的格式
- **能量检查**：强调能量计算的重要性
- **目标选择**：说明如何指定攻击目标

#### 3.4.2 地图选择（MAP）提示词

**结构分析：**
```text
[系统指令] You are currently playing Slay the Spire as the {职业}...
[状态信息] Current HP: {生命值}, Max HP: {最大生命值}, Gold: {金币}, Floor: {楼层}, Act: {章节}
[资源信息] Potions: {药水列表}, Relics: {遗物列表}
[地图信息] You are currently at the map screen and you need to choose where to go next.
[选项列表] Your choices are: \n- {选项1}\n- {选项2}...
[符号解释] 隐含的符号映射（M→普通敌人，E→精英敌人等）
[行动指南] 说明如何使用{choose}动作选择
[反思要求] Reflect a little bit first on the current situation and what the consequences of each choice might be.
```

**符号映射系统：**
- `M` → "Normal Enemy"（普通敌人）
- `E` → "Elite Enemy"（精英敌人）
- `$` → "Shop"（商店）
- `?` → "?"（事件房间）
- `R` → "Rest Site"（休息点）
- `T` → "Treasure"（宝藏）

#### 3.4.3 商店场景（SHOP_SCREEN）提示词

**结构分析：**
```text
[系统指令] You are currently playing Slay the Spire as the {职业}...
[状态信息] Current HP: {生命值}, Max HP: {最大生命值}, Gold: {金币}, Floor: {楼层}, Act: {章节}
[资源信息] Potions: {药水列表}, Relics: {遗物列表}
[场景说明] You are currently in a shop. Reflect on what you need and what you can afford.
[商品分类] Shop items:\nCards:\n{卡牌商品}\nRelics:\n{遗物商品}\nPotions:\n{药水商品}
[卡牌移除] Card removal: {移除卡牌选项和价格}
[行动指南] 详细说明如何购买、移除卡牌、丢弃药水
[金币检查] After choosing what items you want to buy, check if you have enough gold by adding together their costs in a math equation...
[格式警告] VERY IMPORTANT!!! Remember, every time you write an action inside curly brackets it will be executed no matter what...
```

**特殊处理：**
- **价格检查**：要求AI进行数学计算验证 affordability
- **库存管理**：考虑药水槽位限制
- **批量购买**：支持一次购买多个物品
- **卡牌移除**：特殊的多步骤操作流程

#### 3.4.4 事件场景（EVENT/REST）提示词

**结构分析：**
```text
[系统指令] You are currently playing Slay the Spire as the {职业}...
[状态信息] Current HP: {生命值}, Max HP: {最大生命值}, Gold: {金币}, Floor: {楼层}, Act: {章节}
[资源信息] Potions: {药水列表}, Relics: {遗物列表}
[事件信息] You are currently in an event called '{事件名称}'.
[事件文本] The event text is: '{事件描述}'.（如果存在）
[选项列表] Your choices are:\n- {选项1}\n- {选项2}...
[行动指南] 说明如何使用{choose}动作选择
[反思要求] Reflect a little bit first on the current situation and what the consequences of each choice might be.
```

**变体处理：**
- **休息点**：选项不同（休息、锻炉、遗物交互）
- **多步骤事件**：使用`keep_messages`保持对话历史
- **自动处理**：当`choice_list`长度为1时自动选择

#### 3.4.5 卡牌奖励场景（CARD_REWARD）提示词

**结构分析：**
```text
[系统指令] You are currently playing Slay the Spire as the {职业}...
[状态信息] Current HP: {生命值}, Max HP: {最大生命值}, Gold: {金币}, Floor: {楼层}, Act: {章节}
[资源信息] Potions: {药水列表}, Relics: {遗物列表}
[场景说明] You are currently being offered a choice of cards. Reflect on what you need and what would be most beneficial.
[卡牌列表] {卡牌1名称} ({能量消耗} Energy): {效果描述}\n{卡牌2名称}...
[行动指南] 说明如何使用{choose}选择或{skip}跳过
[反思要求] Reflect a little bit first on the current situation and what the consequences of each choice might be.
[跳过选项] If you don't think any of the cards are beneficial to your deck, you can choose to skip this reward by typing {skip}
```

#### 3.4.6 提示词设计原则

**一致性原则：**
1. **统一格式**：所有动作使用`{action}`格式
2. **明确索引**：选项和敌人使用数字索引（0-based）
3. **完整上下文**：提供决策所需的所有相关信息
4. **操作指南**：每个场景都有具体的操作说明

**心理学设计：**
1. **反思要求**：强制AI先思考再行动，减少 impulsive 决策
2. **数学验证**：要求进行能量和金币计算，避免算术错误
3. **警告强调**：使用"VERY IMPORTANT!!!"强调关键规则
4. **示例提供**：给出具体的动作示例，减少格式错误

**错误预防机制：**
1. **格式隔离**：强调花括号`{}`仅用于动作，避免误用
2. **能量检查**：要求验证能量是否足够
3. **目标验证**：检查卡牌是否在手牌中，目标是否有效
4. **状态同步**：商店购买后自动更新金币和商品列表

**提示词优化策略：**
1. **信息分层**：按重要性组织信息，重要信息在前
2. **模板复用**：相似场景使用相同模板结构
3. **动态调整**：根据游戏状态调整提示词内容
4. **历史利用**：多步骤场景保持对话历史连续性

#### 3.4.7 提示词原文示例

以下是从 `gamestatetooutput.py` 文件中提取的关键场景提示词原文。完整代码可在 [`gamestatetooutput.py`](../gamestatetooutput.py) 文件中查看。

**1. 基础提示词模板（第96-107行）：**
```python
prompt = f"""You are currently playing Slay the Spire as the {state["class"][0] + state["class"].lower()[1:]}. Cards have their energy cost in parenthesis next to them. Only use curly brackets when you perform an action.
Game state:
Current HP: {state["current_hp"]}
Max HP: {state["max_hp"]}
Gold: {state["gold"]}
Floor: {state["floor"]}
Act: {state["act"]}

Potions:
{potions_str}
Relics:
{relics_str}
"""
```

**2. 战斗场景提示词（第235-250行）：**
```python
prompt += f"""You are currently in combat.

Card descriptions:
{card_descriptions}
Draw pile:
{draw_pile}
Discard pile:
{discard_pile}
Your hand:
{hand}
Energy: {state["combat_state"]["player"]["energy"]}
{player_powers}
Enemies:
{monsters}

Reflect first on the current and what you should do. The energy cost of each card is next to the name of the card inside parenthesis. It is very important that you look at how much energy you have and if you have enough energy to play the cards you want to play. Please ensure you have enough energy for the cards you want to play. You can ONLY play cards that are currently in your hand. To play a card from your hand, type '{{play}}' with the name of the card and the target index if the card requires a target. For example, if you want to play a 'Strike', type '{{play Strike 0}}'. This will play the strike card against the enemy with index 0. If you want to play a card which does not have a target, like a defend, you don't need to include the target index. To end your turn, type '{{end}}'. To use a potion use the {{potion}} action. For example, if you want to use your first potion, type {{potion use 0}}. 0 is the index of the potion slot with the potion you want to play, so the second potion slot is index 1 and so on. If the potion requires a target enemy, add the index of that enemy after the potion slot index. Write a list of these actions in the order you want to perform them in. If you are playing a special card that requires you to make another choice after playing it, like if you draw a new card and you want to see that card before doing anything else, simply don't do any other actions after that and you will be prompted with the new game state. Ending your turn will end your turn, so you should only do that when you are sure you don't want to do anything else. After thinking through what cards you want to play, double check if you have enough energy to play all those cards by adding together all their energy costs in a math equation. VERY IMPORTANT!!! Do NOT use curly brackets anywhere else except when you are performing an action. If you use curly brackets anywhere else, the action inside the curly brackets will be executed no matter what, so be careful to not use curly brackets when planning your actions."""
```

**3. 地图选择提示词（第140-141行）：**
```python
prompt += "You are currently at the map screen and you need to choose where to go next. Your choices are: \n- " + "\n- ".join(choices.keys())
prompt += f"\n\nReflect a little bit first on the current situation and what the consequences of each choice might be. Then, make a choice by typing '{{choose}}' with the choice you want to make. For example, if you want to go to the '{list(choices.keys())[0]}', type '{{choose 0}}' as 0 is the index of that choice. The second option is index 1 and so on."
```

**4. 商店场景提示词（第272-281行，节选）：**
```python
prompt += f"""You are currently in a shop. Reflect on what you need and what you can afford. To buy an item, type '{{buy}}' with the name of the item. For example, if you want to buy a 'card removal', type '{{buy card removal cardname}}'. If you choose to buy a card removal, include the name of the card you want to remove. To buy a regular card, relic, or potion, it is simply '{{buy name}}'. Write a list of these actions to buy multiple things. If you want to buy a potion, ensure you have an empty potion slot first so you have room to pick it up. If you need room and want to discard a potion, use the action {{potion discard}} followed by the index of the potion slot of the potion you want to discard. For example, to remove ur first potion, type {{potion discard 0}}. After choosing what items you want to buy, check if you have enough gold by adding together their costs in a math equation before making your final decision. VERY IMPORTANT!!! Remember, every time you write an action inside curly brackets it will be executed no matter what, so be careful to not use curly brackets when planning ur actions.

Shop items:
Cards:
{cards}
Relics:
{relics}
Potions:
{potions}
"""
```

**5. 事件/休息点提示词（第160-161行）：**
```python
prompt += f"""You are currently in an event called '{state["screen_state"]["event_name"] if state["screen_type"] == "EVENT" else "Rest"}'.{event_text} Your choices are:
- """ + "\n- ".join(choices) + f"\n\nReflect a little bit first on the current situation and what the consequences of each choice might be. Then, make a choice by typing '{{choose}}' with the choice you want to make. For example, if you want to choose the first option, type '{{choose 0}}' as 0 is the index of that choice. The second option is index 1 and so on."""
```

**6. 卡牌奖励提示词（第302-303行）：**
```python
prompt += f"""You are currently being offered a choice of cards. Reflect on what you need and what would be most beneficial. The energy cost of each card is written in parenthesis next to it. Your choices are:
""" + cards + f"\nReflect a little bit first on the current situation and what the consequences of each choice might be. Then, make a choice by typing '{{choose}}' with the choice you want to make. For example, if you want to choose the first card, type '{{choose 0}}' as 0 is the index of that choice. The second option is index 1 and so on. If you don't think any of the cards are beneficial to your deck, you can choose to skip this reward by typing {{skip}}"""
```

**提示词文件位置：**
所有提示词代码都位于 `gamestatetooutput.py` 文件的 `gamestate_to_output()` 函数中。该函数约500行，包含了所有场景的提示词构建逻辑。由于提示词较长，建议直接查看源码文件以了解完整实现。

## 4. 游戏领域知识表示
### 4.1 结构化知识库设计

SlayTheSpireAI 采用**模块化、结构化的知识库设计**，将游戏领域知识分为四大类别，每类以独立的JSON文件存储：

```
data/
├── cardlist.json          # 卡牌知识：名称 → 效果描述
├── reliclist.json         # 遗物知识：名称 → 效果描述
├── powerlist.json         # 状态效果知识：名称 → 效果描述
└── potionlist.json        # 药水知识：名称 → 效果描述
```

**知识库设计原则：**

1. **单一职责**：每类知识独立存储，便于维护和更新
2. **键值对结构**：使用名称作为键，效果描述作为值，实现O(1)查找
3. **小写标准化**：所有键转换为小写，确保大小写不敏感匹配
4. **自然语言描述**：效果描述使用游戏内的自然语言文本，便于AI理解
5. **版本化管理**：JSON文件便于版本控制和 diff 查看

**数据结构示例：**
```json
{
  "Strike": "Deal 6 damage.",
  "Strike+": "Deal 9 damage.",
  "Defend": "Gain 5 Block.",
  "Defend+": "Gain 8 Block.",
  "Bash": "Deal 8 damage. Apply 2 Vulnerable.",
  "Bash+": "Deal 10 damage. Apply 3 Vulnerable."
}
```

**知识加载机制：**
在 `gamestatetooutput.py` 中，知识库在模块加载时初始化：
```python
with open(os.path.join(dir_path, "cardlist.json"), "r", encoding="utf-8") as f:
    cardlist = json.load(f)
# 转换为小写键
cardlist = {k.lower(): v for k, v in cardlist.items()}
```

### 4.2 卡牌、遗物、状态效果、药水知识存储

#### 4.2.1 卡牌知识库（cardlist.json）

**内容范围**：包含《杀戮尖塔》所有职业的所有卡牌，包括基础卡牌、特殊卡牌、状态卡牌等。

**数据结构特点：**
- **键**：卡牌名称（如 "Strike", "Defend", "Bash+"）
- **值**：完整的卡牌效果描述文本
- **升级版本**：使用 "+" 后缀标识升级版卡牌（如 "Strike" vs "Strike+"）

**示例条目：**
```json
{
  "Anger": "Deal 6 damage. Add a copy of this card to your discard pile.",
  "Anger+": "Deal 8 damage. Add a copy of this card to your discard pile.",
  "Armaments": "Gain 5 Block. Upgrade a card in your hand for the rest of combat.",
  "Armaments+": "Gain 5 Block. Upgrade ALL cards in your hand for the rest of combat.",
  "Body Slam": "Deal damage equal to your current Block.",
  "Clash": "Can only be played if every card in your hand is an Attack. Deal 14 damage."
}
```

#### 4.2.2 遗物知识库（reliclist.json）

**内容范围**：所有遗物效果，包括初始遗物、常见遗物、稀有遗物、Boss遗物等。

**数据结构特点：**
- **键**：遗物名称（如 "Burning Blood", "Cracked Core"）
- **值**：遗物效果描述，通常以 "At the start/end of..." 开头

**示例条目：**
```json
{
  "Burning Blood": "At the end of combat, heal 6 HP.",
  "Cracked Core": "At the start of each combat, Channel 1 Lightning.",
  "Pure Water": "At the start of each combat, add a Miracle into your hand.",
  "Ring of the Snake": "At the start of each combat, draw 2 additional cards.",
  "Akabeko": "Your first Attack each combat deals 8 additional damage.",
  "Anchor": "Start each combat with 10 Block."
}
```

#### 4.2.3 状态效果知识库（powerlist.json）

**内容范围**：所有状态效果（Power），包括增益效果（如力量、敏捷、集中）和减益效果（如脆弱、虚弱、中毒）。

**数据结构特点：**
- **键**：状态效果名称（如 "Strength", "Dexterity", "Vulnerable"）
- **值**：效果描述，通常包含 "Gain X..." 或 "Lose X..." 格式
- **参数化**：使用 "X" 作为数量占位符，运行时替换为实际数值

**示例条目：**
```json
{
  "Strength": "Increases attack damage by X.",
  "Dexterity": "Increases block gained from cards by X.",
  "Vulnerable": "Increases damage taken by 50%. Lasts X turns.",
  "Weak": "Reduces attack damage by 25%. Lasts X turns.",
  "Poison": "At the start of turn, lose X HP. Halved at end of turn."
}
```

#### 4.2.4 药水知识库（potionlist.json）

**内容范围**：所有药水效果，包括攻击药水、技能药水、能力药水、实用药水等。

**数据结构特点：**
- **键**：药水名称（如 "Attack Potion", "Skill Potion"）
- **值**：药水效果描述，说明使用后的效果

**示例条目：**
```json
{
  "Attack Potion": "Choose 1 of 3 random Attack cards to add to your hand, it costs 0 this turn.",
  "Skill Potion": "Choose 1 of 3 random Skill cards to add to your hand, it costs 0 this turn.",
  "Power Potion": "Choose 1 of 3 random Power cards to add to your hand, it costs 0 this turn.",
  "Fire Potion": "Deal 20 damage to an enemy.",
  "Explosive Potion": "Deal 10 damage to ALL enemies."
}
```

### 4.3 知识库构建与维护

**原始数据来源：**
知识库最初从游戏的文本文件或数据库提取，通过专门的处理器脚本转换为JSON格式。

**处理器文件示例：**
在 `data/` 目录中可能存在的处理器文件：
- `cardlistprocessor.py`：将原始卡牌数据转换为 `cardlist.json`
- `reliclistprocessor.py`：将原始遗物数据转换为 `reliclist.json`
- 类似的文件用于 `powerlist.json` 和 `potionlist.json`

**构建流程：**
```
原始游戏数据（文本/CSV/其他格式）
    ↓
数据提取脚本（Python）
    ↓
清理和标准化（去除重复、修正格式）
    ↓
转换为JSON格式
    ↓
验证和测试（确保键值对应正确）
    ↓
部署到知识库
```

**维护策略：**
1. **版本同步**：当游戏更新时，需要相应更新知识库
2. **错误修正**：发现描述错误时及时修正
3. **扩展性**：新卡牌、遗物等可以方便地添加到现有结构中
4. **兼容性**：保持向后兼容，避免破坏现有代码

**质量保证措施：**
- **完整性检查**：确保所有游戏元素都有对应条目
- **一致性验证**：格式和描述风格保持一致
- **大小写处理**：统一转换为小写进行匹配
- **特殊字符处理**：正确处理引号、换行符等

### 4.4 知识在决策中的应用方式

#### 4.4.1 知识查找机制

在 `gamestatetooutput.py` 中，知识查找通过简单的字典查找实现：

```python
# 卡牌知识查找
if card["name"].lower() not in cardlist:
    debug_print("Unknown card:", card["name"])
else:
    card_descriptions += f"{card}: {cardlist[card]}\n"

# 遗物知识查找
if relic['name'].lower() not in reliclist:
    debug_print("Unknown relic:", relic['name'])

# 状态效果知识查找
if power['name'].lower() not in powerlist:
    debug_print("Unknown power:", power['name'])

# 药水知识查找
if potion['name'].lower() not in potionlist:
    debug_print("Unknown potion:", potion['name'])
```

#### 4.4.2 知识集成到提示词

知识在构建提示词时动态集成：

1. **卡牌描述集成**：
```python
card_descriptions = ""
for card in unique_cards:
    if card not in cardlist:
        debug_print("Unknown card:", card)
        continue
    card_descriptions += f"{card}: {cardlist[card]}\n"

prompt += f"""Card descriptions:
{card_descriptions}"""
```

2. **状态效果描述集成**：
```python
player_powers = ""
for power in state["combat_state"]["player"]["powers"]:
    if power['name'].lower() not in powerlist:
        debug_print("Unknown power:", power['name'])
    else:
        # 替换 "X" 为实际数值
        description = powerlist[power['name'].lower()].replace('X', str(power['amount']))
        player_powers += f"- {power['amount']} {power['name']} ({description})\n"
```

3. **敌人状态效果集成**：
```python
powers_str = ', '.join([
    f"{power['amount']} {power['name']} "
    f"({powerlist[power['name'].lower()].replace('X', str(power['amount']))})"
    for power in monster['powers']
])
```

#### 4.4.3 知识应用的局限性

1. **静态知识限制**：知识库是静态的，无法动态适应游戏变化
2. **组合效果缺失**：无法描述卡牌、遗物、状态之间的复杂交互
3. **数值计算依赖**：AI需要自行进行数值计算，可能出错
4. **更新延迟**：游戏更新后，知识库需要手动更新

#### 4.4.4 知识表示优化建议

1. **结构化增强**：将效果分解为可计算的结构化数据
2. **交互关系建模**：增加卡牌、遗物、状态之间的关联关系
3. **数值参数化**：将效果中的数值提取为可计算的参数
4. **条件逻辑描述**：增加条件触发逻辑的描述

## 5. AI 策略改进方案

### 5.1 当前策略的局限性分析

基于对 SlayTheSpireAI 项目的深入分析，当前基于大语言模型提示工程的策略存在以下局限性：

#### 5.1.1 计算成本与响应延迟
- **API调用成本**：每次决策都需要调用GPT-4/Claude API，长期运行成本高昂
- **响应延迟**：LLM推理需要时间，不适合需要快速反应的场景
- **令牌消耗**：复杂的游戏状态描述消耗大量令牌，增加成本

#### 5.1.2 决策一致性与可重复性
- **随机性**：虽然温度设为0，但LLM仍有不可预测性
- **缺乏长期记忆**：每个决策基本独立，缺乏对长期策略的连贯性
- **策略漂移**：相同的游戏状态可能得到不同的决策结果

#### 5.1.3 知识表示与推理限制
- **静态知识库**：游戏知识是静态的，无法动态学习新策略
- **组合爆炸**：无法有效处理卡牌、遗物、状态间的复杂交互
- **数值计算依赖**：LLM不擅长精确的数值计算，容易产生算术错误
- **概率推理不足**：对随机事件（如抽牌概率）的处理能力有限

#### 5.1.4 游戏特定挑战
- **长期规划不足**：难以进行多步前瞻性规划（如卡组构建策略）
- **风险评估主观**：对生命值、资源等风险评估依赖LLM的主观判断
- **元游戏知识缺乏**：对游戏机制、敌人模式等元知识理解有限
- **高难度适应性差**：在更高难度下，策略可能不够优化

#### 5.1.5 技术架构限制
- **单次决策模式**：每次只生成当前动作，缺乏整体行动计划
- **错误恢复机制薄弱**：对无效动作的处理不够 robust
- **缺乏学习能力**：无法从成功或失败中学习经验

### 5.2 改进方向一：增强学习与经验积累

#### 5.2.1 强化学习框架集成
**核心思想**：将LLM作为高级策略生成器，与强化学习（RL）算法结合。

**实施方案：**
```
游戏环境（Slay the Spire）
    ↓
状态表示（简化特征向量）
    ↓
强化学习智能体（PPO、DQN等）
    ↓
动作空间（离散动作：出牌、选择等）
    ↓
奖励函数设计（生命值变化、获胜、资源获取等）
    ↓
训练与优化
    ↓
LLM微调（使用RL经验数据微调模型）
```

**奖励函数设计：**
- **即时奖励**：造成伤害、获得护甲、消耗能量效率
- **中期奖励**：生命值保持、资源获取、卡组优化
- **长期奖励**：关卡通过、Boss击败、高难度通关

#### 5.2.2 经验回放与模仿学习
**经验库构建：**
- 记录成功游戏轨迹作为专家示范
- 收集人类高手玩家的游戏数据
- 建立状态-动作-奖励三元组数据库

**模仿学习应用：**
- 使用行为克隆（Behavior Cloning）学习专家策略
- 逆强化学习推断潜在奖励函数
- 数据增强生成更多训练样本

#### 5.2.3 课程学习策略
**难度渐进：**
1. **初级阶段**：简单敌人、固定卡组、低难度
2. **中级阶段**：标准敌人、自定义卡组、中等难度
3. **高级阶段**：精英敌人、优化卡组、高难度
4. **专家阶段**：Boss战斗、完美卡组、最高难度

**迁移学习：**
- 在低难度学到的策略迁移到高难度
- 跨职业知识迁移（铁甲战士→静默猎手）
- 通用策略模式提取

### 5.3 改进方向二：蒙特卡洛树搜索与规划

#### 5.3.1 MCTS与LLM结合架构
**混合架构设计：**
```
当前游戏状态
    ↓
LLM快速评估（提供启发式价值）
    ↓
MCTS扩展（模拟未来可能的状态）
    ↓
LLM策略指导（修剪无效分支）
    ↓
价值网络评估（预测胜率）
    ↓
选择最优动作序列
```

**优势结合：**
- **LLM的直觉**：快速识别关键决策点
- **MCTS的严谨**：系统探索决策空间
- **价值网络的预测**：准确评估长期收益

#### 5.3.2 状态抽象与剪枝
**状态简化策略：**
- **特征提取**：将复杂游戏状态简化为关键特征向量
- **对称性利用**：识别等价状态减少搜索空间
- **启发式剪枝**：基于游戏知识提前排除明显劣策略

**搜索优化：**
- **并行模拟**：同时探索多个决策分支
- **自适应深度**：根据决策重要性调整搜索深度
- **缓存机制**：存储常见状态的计算结果

#### 5.3.3 长期规划框架
**多步规划：**
- **战斗规划**：规划整个战斗的卡牌使用序列
- **楼层规划**：规划整个楼层的路径选择
- **卡组规划**：规划卡组构建的长期策略

**不确定性处理：**
- **概率建模**：对抽牌、随机事件建立概率模型
- **稳健规划**：寻找对随机性不敏感的稳健策略
- **应急计划**：为主计划准备备用方案

### 5.4 改进方向三：专业模型微调与蒸馏

#### 5.4.1 领域特定模型微调
**训练数据构建：**
- **游戏轨迹数据**：收集大量游戏状态-动作对
- **专家注释数据**：人类高手对决策的注释和解释
- **合成数据生成**：通过模拟生成更多训练样本

**微调策略：**
- **指令微调**：针对《杀戮尖塔》的特定指令进行微调
- **多任务学习**：同时学习战斗决策、卡组构建、资源管理
- **持续学习**：随着游戏进展不断更新模型

#### 5.4.2 知识蒸馏与模型压缩
**蒸馏流程：**
```
大型教师模型（GPT-4/Claude）
    ↓
生成决策训练数据
    ↓
训练小型学生模型
    ↓
部署本地化推理
```

**压缩技术：**
- **量化**：降低模型精度减少计算需求
- **剪枝**：移除不重要的神经元和连接
- **知识蒸馏**：将大模型知识转移到小模型

#### 5.4.3 专业化模型架构
**模块化设计：**
- **战斗专家模块**：专门处理战斗决策
- **地图专家模块**：专门处理路径选择
- **商店专家模块**：专门处理购物决策
- **元控制器**：协调各专家模块工作

**混合专家系统：**
```
输入：游戏状态
    ↓
门控网络（选择相关专家）
    ↓
专家网络集合（并行处理）
    ↓
结果集成（加权组合）
    ↓
输出：决策动作
```

### 5.5 改进方向四：多智能体协作与专家系统

#### 5.5.1 多智能体架构
**角色分工：**
- **战术家**：处理当前回合的即时决策
- **战略家**：规划长期卡组构建和发展方向
- **评估师**：评估当前状态的风险和机会
- **记忆者**：记录游戏历史和经验教训

**协作机制：**
- **共识决策**：多个智能体投票决定最终动作
- **辩论系统**：智能体之间辩论各自方案的优劣
- **权威层次**：不同场景下不同智能体具有决策权威

#### 5.5.2 基于规则的专家系统增强
**规则库构建：**
- **基础规则**：游戏基本规则和约束
- **策略规则**：常见游戏策略和技巧
- **启发式规则**：经验法则和快捷决策

**混合推理：**
```
输入：游戏状态
    ↓
规则匹配（快速决策）
    ↓
如果匹配成功 → 应用规则
    ↓
如果匹配失败 → LLM推理
    ↓
输出：决策动作
```

#### 5.5.3 人类专家知识集成
**知识获取：**
- **专家访谈**：采访高水平玩家获取策略知识
- **社区知识**：从游戏社区、论坛、攻略收集知识
- **游戏数据挖掘**：分析大量游戏数据发现模式

**知识表示：**
- **结构化规则**：if-then形式的决策规则
- **案例库**：典型游戏场景和解决方案
- **模式库**：常见游戏模式和应对策略

### 5.6 实施路径建议

#### 5.6.1 短期改进（1-3个月）
1. **优化提示词工程**：
   - 基于游戏数据分析优化提示词模板
   - 增加更多约束和指导减少错误
   - 实现提示词的动态调整

2. **基础增强学习集成**：
   - 实现简单的奖励函数和状态表示
   - 收集基础游戏数据进行模仿学习
   - 在低难度下验证增强学习效果

3. **本地模型部署**：
   - 微调小型开源模型（如Llama、Qwen）
   - 实现本地推理减少API依赖
   - 建立模型缓存机制

#### 5.6.2 中期发展（3-12个月）
1. **混合架构开发**：
   - 实现MCTS与LLM的初步结合
   - 开发状态抽象和搜索优化算法
   - 建立长期规划框架

2. **专业化模型训练**：
   - 收集大规模游戏数据
   - 训练领域特定模型
   - 实现知识蒸馏和模型压缩

3. **多智能体系统**：
   - 设计智能体角色和分工
   - 实现协作决策机制
   - 集成基于规则的专家系统

#### 5.6.3 长期愿景（1-3年）
1. **完全自主智能体**：
   - 实现在最高难度下的稳定通关
   - 达到或超越人类顶尖玩家水平
   - 具备自适应学习能力

2. **通用游戏AI框架**：
   - 将技术推广到其他卡牌游戏
   - 建立通用的游戏AI架构
   - 开源工具和模型供社区使用

3. **科学研究贡献**：
   - 在决策理论、强化学习等领域做出贡献
   - 发表学术论文和开源代码
   - 推动游戏AI研究发展

#### 5.6.4 风险评估与缓解
1. **技术风险**：
   - **风险**：复杂架构难以实现和调试
   - **缓解**：采用渐进式开发，先验证核心概念

2. **成本风险**：
   - **风险**：大规模训练和API调用成本高昂
   - **缓解**：优先使用开源模型和本地推理

3. **游戏更新风险**：
   - **风险**：游戏更新导致策略失效
   - **缓解**：设计自适应机制，定期更新知识库

4. **性能风险**：
   - **风险**：实时决策性能不足
   - **缓解**：优化算法，使用缓存和预计算

### 5.7 常见问题解答（Q&A）

#### Q1: 药水知识库（potionlist.json）是否包含所有药水？遇到新药水会动态添加到data文件夹吗？

**A:** 基于代码分析，药水知识库是**静态全量**的，但**不会动态更新**。

**当前实现机制：**

1. **静态加载**：药水知识在程序启动时从 `data/potionlist.json` 一次性加载：
   ```python
   with open(os.path.join(dir_path, "potionlist.json"), "r", encoding="utf-8") as f:
       potionlist = json.load(f)
   potionlist = {k.lower(): v for k, v in potionlist.items()}  # 转换为小写键
   ```

2. **未知药水处理**：当遇到不在 `potionlist` 中的药水时，程序**只会输出调试信息，不会自动添加**：
   ```python
   if potion['name'].lower() not in potionlist:
       debug_print("Unknown potion:", potion['name'])  # 仅警告，不添加
   ```

3. **检查场景**：在三个场景中都会检查药水是否已知：
   - 玩家当前携带的药水
   - 商店出售的药水
   - 战斗奖励中的药水

**知识库更新流程：**

药水数据需要通过专门的处理器脚本**手动更新**：
```
data/potionlist.txt（原始数据）
    ↓
data/potionlistprocessor.py（处理脚本）
    ↓
data/potionlist.json（最终知识库）
```

**处理器脚本工作方式**（`data/potionlistprocessor.py`）：
```python
# 从txt文件读取原始数据
with open("potionlist.txt", "r") as f:
    lst = f.read().split("\n")
    jsonn = {}
    for x in lst:
        if x and len(x.split("\t")) > 1:
            l = x.split("\t")
            jsonn[l[0]] = l[2]  # 名称 → 描述
# 写入JSON文件
with open("potionlist.json", "w") as f:
    f.write(json.dumps(jsonn, indent=4))
```

**"全量性"评估：**

| 方面 | 当前状态 | 说明 |
|------|----------|------|
| **覆盖范围** | ✅ 基础游戏全量 | 包含《杀戮尖塔》原版所有药水 |
| **动态更新** | ❌ 不支持 | 遇到新药水仅警告，不添加 |
| **更新方式** | 手动运行处理器脚本 | 需编辑txt文件并重新生成json |
| **扩展性** | 有限 | 需要手动维护知识库 |

**直接回答：**
1. **药水是全量的吗？** → **是的**，对于《杀戮尖塔》基础游戏，`potionlist.json` 包含了所有原版药水。
2. **遇到新药水会添加到data文件夹吗？** → **不会**，程序只会输出调试信息，需要手动更新 `potionlist.txt` 并运行 `potionlistprocessor.py` 来更新知识库。

**改进建议：**
如果需要支持Mod或未来游戏更新，建议实现动态学习机制：
```python
# 伪代码：动态学习未知药水
if potion_name.lower() not in potionlist:
    # 1. 记录未知药水出现
    log_unknown_potion(potion_name, context)
    # 2. 尝试从游戏获取描述
    description = get_potion_description_from_game(potion_name)
    if description:
        # 3. 动态添加到内存字典
        potionlist[potion_name.lower()] = description
        # 4. 可选：保存到临时文件
        mark_for_potionlist_update(potion_name, description)
```

## 6. 参考资料
### 6.1 项目文件清单

**核心源代码文件：**
- `main.py` - 主程序入口，UI和通信模块
- `gamestatetooutput.py` - AI决策核心逻辑，包含提示词构建和LLM调用
- `data/cardlist.json` - 卡牌知识库（名称 → 效果描述）
- `data/reliclist.json` - 遗物知识库（名称 → 效果描述）
- `data/powerlist.json` - 状态效果知识库（名称 → 效果描述）
- `data/potionlist.json` - 药水知识库（名称 → 效果描述）
- `logs/` - 游戏状态日志目录（自动生成）

**可能存在的处理器文件（用于知识库构建）：**
- `data/cardlistprocessor.py` - 卡牌数据转换脚本
- `data/reliclistprocessor.py` - 遗物数据转换脚本
- `data/powerlistprocessor.py` - 状态效果数据转换脚本
- `data/potionlistprocessor.py` - 药水数据转换脚本

**项目配置文件：**
- 可能的配置文件、环境变量文件等

### 6.2 相关技术文档

**游戏相关：**
- **《杀戮尖塔》（Slay the Spire）官方文档**：游戏机制和规则
- **Communication Mod**：用于游戏状态获取和动作执行的Mod
  - GitHub仓库：https://github.com/ForgottenArbiter/CommunicationMod
  - 安装和使用指南

**AI/ML技术：**
- **OpenAI GPT API文档**：https://platform.openai.com/docs/api-reference
- **Anthropic Claude API文档**：https://docs.anthropic.com/claude/docs
- **大语言模型提示工程指南**：
  - OpenAI Cookbook: https://cookbook.openai.com
  - Anthropic Prompt Engineering: https://docs.anthropic.com/claude/docs/prompt-engineering

**游戏AI研究：**
- **强化学习在游戏中的应用**：
  - DeepMind StarCraft II: https://deepmind.com/blog/article/alphastar-mastering-real-time-strategy-game-starcraft-ii
  - OpenAI Dota 2: https://openai.com/research/dota-2
- **蒙特卡洛树搜索（MCTS）**：
  - 原始论文：*A Survey of Monte Carlo Tree Search Methods*
  - 在围棋等游戏中的应用

**Python相关技术：**
- **Tkinter GUI编程**：Python标准GUI库文档
- **JSON处理**：Python `json` 模块文档
- **正则表达式**：Python `re` 模块文档
- **多线程编程**：Python `threading` 模块文档

**类似项目参考：**
- **Slay the Spire AI项目**：
  - 其他基于规则的AI实现
  - 基于机器学习的AI研究
- **卡牌游戏AI研究**：
  - Hearthstone AI研究
  - Magic: The Gathering AI研究

**开发工具：**
- **Git版本控制**：项目代码管理
- **Python虚拟环境**：依赖隔离和管理
- **日志分析工具**：用于分析游戏日志和AI决策

### 6.3 项目使用说明

**环境配置：**
1. 安装Python 3.8+
2. 安装依赖：`pip install anthropic openai`
3. 设置API密钥环境变量：
   ```bash
   export CLAUDE_API_KEY="your_claude_api_key"
   export OPENAI_API_KEY="your_openai_api_key"
   ```
4. 安装Slay the Spire Communication Mod

**运行步骤：**
1. 启动Slay the Spire游戏并加载Communication Mod
2. 运行AI程序：`python main.py`
3. 在游戏中选择"Automaton"选项开始自动化游戏
4. 使用UI界面监控和控制AI决策过程

**配置选项：**
- AI模型切换：在`gamestatetooutput.py`中修改`model`变量
- 温度设置：调整`temperature`参数控制决策随机性
- 日志级别：通过UI界面控制调试信息输出

**故障排除：**
- API连接问题：检查网络连接和API密钥
- 游戏通信失败：检查Communication Mod安装
- 决策错误：查看调试信息和日志文件
- 性能问题：考虑使用更小的模型或本地推理

