# Overview

概述：这是一个设计文档，说明了 v0.5 的我们希望进行的任务和技术实现方式
状态：草稿
时间：2026年1月5日

## Goal 1: 当 llm 输出了 parse 错误时进行重试

### background
有的时候 llm 会出现给出错误指令的情况，其中一个情况就是他会给一个 has_target = false 的牌一个 target. 

一个例子：
@trace_runs/20260105-171210-run_fda7065f/events.jsonl:933-934 这里输出了 {"command":"PLAY 4 2"}, 这是我们 parse 的结果。

llm raw output 在这里
@trace_runs/20260105-171210-run_fda7065f/events.jsonl:928-929 

{"payload":{"action":{"card_uuid":"1fe3040a-ac96-4a37-9b23-b77cca3a798a","target_index":2,"type":"PLAY"},"errors":[],"format":"action_plan_v0_4_obj","memory":null,"plan":"After drawing, use remaining 1 energy to play Bite+ for damage and healing, then end turn. Next turn, leverage any drawn cards (especially Spot Weakness+ to gain Strength or Reaper+ for healing) to finish the enemy while surviving the incoming attack.","reason":"Exhaust Bash to draw 3 cards, digging for Spot Weakness+ or Reaper+ to scale Strength and heal. This thins the deck and provides card advantage."},"plan_id":"plan_28cf7883","run_id":"run_fda7065f","scene":"COMBAT","ts":"2026-01-05T12:59:07.193568+00:00","type":"instructions_parsed"}


但是此时在
C:\Users\Peiguang\Documents\workspace\slayTheSpireLlmBot\trace_runs\20260105-171210-run_fda7065f\blobs\state_plan_28cf7883_00471.json

可是在 state 中，可以查到的信息是：
@trace_runs/20260105-171210-run_fda7065f/blobs/state_plan_28cf7883_00471.json:530-542 

uuid = 1fe3040a-ac96-4a37-9b23-b77cca3a798a 的卡 "has_target": false
因此 llm 的输出不应该有 target_index

### goal

本人的预期是在发生 parse 错误时，让 llm 纠正自己的错误。

### task

1. 我希望如果出现了这种 parse 错误，不再停止 llm auto run. 我们给它一次重试的机会。具体来说，我们把 prompt 重新发送 llm，但是在最后加上我们的错误信息，并要求它修复错误。我们就用多轮对话的方式进行告诉 llm 历史信息，并加上我们新的请求。
2. 我们会告诉 llm，在上一轮对话中，你的指令语法有错误，请你 fix 这个错误。此时会附上程序给出的 error message.
3. 如果 llm 给出的新的指令还是 parse 错误，那么我们停止 llm-auto-run，并报错。

### 设计细节

#### 当错误发生时，我们给出的 error message

我们给 LLM 的 error message 要满足两个目标：

- **机器可读**：方便模型精确定位要改哪一个字段/约束。
- **人类可读**：方便 debug（日志/trace/GUI）快速理解发生了什么。

建议结构（以“追加到 prompt 的一段文本”为载体，其中包含一段 JSON payload）：  

- **error_code**: `ACTION_PARSE_ERROR` / `ACTION_VALIDATION_ERROR` / `ACTION_EXECUTION_ERROR`（三选一）
- **scene**: 当前 scene（例如 `COMBAT`）
- **errors**: `list[str]`，每条为一句话、包含最关键的约束（与程序校验错误对齐）
- **previous_action_object**: 上一轮模型给出的 `action` 对象（只包含 action_object，不包含 raw output）
- **fix_instructions**: 1-3 条“怎么改”的明确要求（例如“删除多余字段”“不要输出多余 key”“仅修正 action”）

示例（has_target=false 但给了 target_index 的场景）：

```json
{
  "error_code": "ACTION_VALIDATION_ERROR",
  "scene": "COMBAT",
  "errors": [
    "PLAY: The card corresponding to the given card_uuid has has_target=false, so the action must not include target_index.",
    "Please only modify the action field to fix the error; the reason/plan can remain unchanged."
  ],
  "previous_action_object": {
    "type": "PLAY",
    "card_uuid": "1fe3040a-ac96-4a37-9b23-b77cca3a798a",
    "target_index": 2
  },
  "fix_instructions": [
    "The output must be strict JSON with exactly these top-level keys: action, reason, plan.",
    "The action object must only contain keys allowed for the given type (do not add extra fields).",
    "To fix this error: remove the invalid target_index, or instead use a card that actually requires a target."
  ]
}
```

#### 当错误发生时，追加到底部的 llm prompt

在原 prompt 末尾追加一个“纠错补丁区块”，用于指导模型**在保持上下文不变**的前提下修复结构化输出错误。

追加模板（只包含上一轮 `action_object` + errors，不包含 raw output）：

```text
=== CORRECTION REQUIRED (Your previous output contained an error, please fix it) ===

In your previous JSON response, the action field was invalid and could not be executed.
Please read the error message below and fix it in your next reply.

[ErrorMessageJSON]
{...see the error message JSON above (includes errors + previous_action_object)...}

Correction requirements (MANDATORY):
1) Your next reply must be a single JSON object—do NOT output any explanations, text, or markdown/code blocks.
2) The top-level keys must be exactly: "action", "reason", "plan" (no more, no less).
3) Only fix the validity of the action; keep the reason/plan the same unless necessary.
4) The action object must follow the protocol:
   - type=PLAY: only allow keys: type, card_uuid, target_index (target_index only included if the card requires a target)
     - If the card's has_target=false from state, then action must omit target_index.
   - type=POTION: only allow keys: type, mode, slot, target_index (target_index only included if the potion requires a target)
     - If the potion's requires_target=false from state, then action must omit target_index.
     - If the potion's requires_target=true from state, then action must include target_index.
5) If you cannot provide a valid action, output action={"type":"WAIT"} and explain the reason in the reason field.

Now provide the corrected strict JSON:
```

### Won't Do

我们只在 PLAY/POTION 指令发生错误的时候进行修复。其它指令先不进行反馈。

### Tech Design

#### Scope / Non-goals

- **Scope（本迭代必须做）**
  - 对 v0.4 输出协议 `{"action","reason","plan"}` 的 **parse/validation 错误**做“单次重试”（最多 1 次；第二次仍失败则停止 auto-run 并报错）。
  - 仅对 **PLAY / POTION 指令相关错误**启用重试（对齐 `Won't Do`）。
    - PLAY：仅在 **COMBAT** 场景下启用（state-aware：`has_target=false` → action 必须省略 `target_index`）。
    - POTION：在 **所有场景**启用（只要 state 有 `game_state.potions`；state-aware：`requires_target=false/true` 决定是否允许/必须包含 `target_index`）。
    - 本迭代只覆盖“target 是否匹配”的错误作为触发条件：
      - PLAY：`has_target=false` 但 action 含 `target_index`
      - POTION：`requires_target=false` 但 action 含 `target_index`；或 `requires_target=true` 但 action 缺少 `target_index`
  - 重试方式：保持 **同一份 prompt 字符串**，在末尾追加 `CORRECTION REQUIRED` 区块（包含 `errors + previous_action_object`），然后对同一 state 再调用 LLM 一次。

- **Non-goals（明确不做）**
  - 不做多次重试（最多 1 次；第二次仍失败则停止 auto-run 并报错）。
  - 不为非 PLAY/POTION 的错误提供“纠错重试”（例如 END/WAIT/CHOOSE 等，先保持现状）。
  - 不依赖 provider-specific 的“多轮 messages 对话状态机”（保持 multi-provider 兼容，仍是单 prompt 字符串）。

#### Data Flow（高层数据流）

```mermaid
flowchart TD
  State[State_Received] --> Prompt[Render_Prompt_v0.4]
  Prompt --> LLM1[LLM_Call_Attempt1]
  LLM1 --> Parse1[Parse_Strict_JSON]
  Parse1 --> Validate1[Validate_Action]
  Validate1 -->|OK| ReturnOK[Return_Suggestion]
  Validate1 -->|FAIL_RetryEligible_And_NotRetried| BuildErr[Build_ErrorMessage_JSON]
  BuildErr --> Append[Append_Correction_Block_To_Prompt]
  Append --> LLM2[LLM_Call_Attempt2]
  LLM2 --> Parse2[Parse_Strict_JSON]
  Parse2 --> Validate2[Validate_Action]
  Validate2 -->|OK| ReturnOK
  Validate2 -->|FAIL| Stop[Stop_AutoRun_And_Report]
```

说明：
- “Parse_Strict_JSON / Validate_Action” 对齐现有 v0.4 管线（`SuggestionGenerator`：strict top-level keys + action schema/available_commands 校验）。
- Retry 仅发生在 `FAIL_RetryEligible_And_NotRetried` 分支。

#### Error 分类与触发条件（与现有实现对齐）

v0.4 当前有两层失败来源（都以 `errors: list[str]` 表达）：

1) **Parse error（结构不合法）**
   - 非 JSON / 夹杂文本 / top-level keys 不等于 `{"action","reason","plan"}` 等。

2) **Validation error（语义/协议不合法）**
   - action schema 不合法（缺字段、类型错误、extra keys）。
   - action 与 `available_commands` 不一致（例如 `PLAY` 不在可用命令里）。
   - **PLAY 的 state-aware 校验（本需求的关键）**：
     - `has_target=false` → action 必须省略 `target_index`
     - `card_uuid` 必须能在当前手牌中找到（否则无法转换成稳定的手牌索引执行）

本迭代只对“PLAY/POTION 的 target 相关错误”触发重试：判断方式建议采用（实现侧可做更精确的分类函数）：
- previous_action_object.type == `PLAY` 且 errors 命中 `has_target=false` 相关约束
- previous_action_object.type == `POTION` 且 errors 命中 `requires_target=false/true` 相关约束

#### Retry Guard（避免无限循环）

需要一个明确的一次性护栏，确保不会进入无限 retry：
- **每个“同一决策 state”最多 retry 1 次**：
  - 方式 A：在 `SuggestionGenerator` 内维护一个布尔 flag（例如 `_play_validation_retry_used`），在成功解析/新 state 到来时清空。
  - 方式 B：基于 `plan_id` / `generation_id` 绑定 attempt=1/2（推荐：trace 更好对齐）。
- 若 attempt2 仍失败：停止 auto-run，错误在 UI/trace 中可见（errors 列表 + previous_action_object）。

#### Prompt 追加块（与上文模板的关系）

当 attempt1 失败并触发重试时：
- 取 attempt1 的 `errors: list[str]`
- 取 attempt1 的 `previous_action_object`（仅 action_object，不包含 raw 输出）
- 构造 error message JSON（见上文“error message”章节）
- 将 `CORRECTION REQUIRED` 区块追加到原 prompt 末尾，再调用 attempt2

注意：
- 追加块必须重复强调 **strict JSON 输出** 与 **top-level keys 精确**，否则模型很可能又输出解释文字导致 parse error。

#### Trace / Logging（可观测性要求）

为了可复盘与定位：
- trace 建议记录 attempt 维度信息（至少 attempt=1/2）：
  - `prompt_rendered`：attempt1 prompt
  - `llm_output`：attempt1 raw
  - `instructions_parsed`：attempt1 parsed（含 errors + action_object）
  - 若触发 retry：
    - `prompt_rendered`：attempt2 prompt（包含 CORRECTION REQUIRED 追加块）
    - `llm_output`：attempt2 raw
    - `instructions_parsed`：attempt2 parsed
- `plan_id` 关联策略（两种都可）：
  - **同一个 plan_id**：payload 增加 `attempt` 字段区分（更像“同一次决策的两次尝试”）
  - **派生 plan_id**：例如 `plan_xxx_a1` / `plan_xxx_a2`（实现更简单，但 UI 需要合并展示时要做额外关联）

**选择**：采用“同一个 plan_id + payload 增加 `attempt`（1/2）字段”的策略。

#### Implementation touch points（影响文件/落点）

建议实现落点（保持与现有 v0.4 结构一致）：
- `suggestion_generator.py`
  - 在 v0.4 strict parse + `_validate_action_obj(...)` 之后，如果 errors 非空：
    - 判断是否为 “PLAY-only 可重试错误”
    - 若可重试且未用过 retry：构造 error message JSON + 追加纠错 prompt + 发起第二次 LLM 调用
    - 若不可重试或已重试：按现有逻辑返回 errors，并由上层停止 auto-run
- `llm_client.py`（可选增强，不作为本迭代硬依赖）
  - 对 OpenAI provider 可考虑启用 `response_format=json_schema` 来减少“非 JSON / 漂移”概率
  - 但它无法表达 `has_target` 这类依赖 state 的约束，因此仍必须保留 validator + retry

#### Acceptance / Tests（最小验收）

最小验收用例（至少 1 条，覆盖本次问题的核心）：
- 输入：COMBAT state 中某张卡 `has_target=false`，但模型 attempt1 输出 `{"type":"PLAY","card_uuid":"...","target_index":2}`
- 期望：
  - attempt1 validation errors 非空
  - 系统触发一次 retry，并在 attempt2 prompt 末尾追加纠错块（包含 errors + previous_action_object）
  - attempt2 输出改为合法的 PLAY（省略 target_index）或选择另一张确实需要 target 的牌
  - 若 attempt2 仍失败：auto-run 停止，并在 UI/trace 可见明确错误原因


## Goal 2: 给当前的 Memory 加入 Summary

### background

在当前的 memory 中，llm 会无法理解自己曾经做过的事情。下面是一个例子。

引用开始

```
### Room Memory

**Room Action History** (unified v0.4 schema):

Your action history in this room. (Starting from the most recent one, listed in reverse chronological order)

[{"action":{"choice_index":0,"type":"CHOOSE"},"plan":"After gold, take relic (Ancient Tea Set), then emerald key, then Power Potion, then evaluate card reward; skip if cards are not synergistic with our strength scaling deck.","reason":"Take gold first as per general advice; gold is useful for shops and removals.","scene":"COMBAT_REWARD"}]

**Our Plan from last move:**

After gold, take relic (Ancient Tea Set), then emerald key, then Power Potion, then evaluate card reward; skip if cards are not synergistic with our strength scaling deck.

### Turn Memory (combat only)
```
引用结束。

在这里我们只能看到 action 是 choice_index: "0"，但大模型看到这样的内容，实际上并不知道之前自己做了什么。

因此我希望能够在 prompt 里说明大模型到底做了什么。

### task

1. 在 llm 常规的 output 中加入 summary. 要求这个 summary 用一句话来总结当前做了什么。
2. 在 memory 中的 Room Memory 加入这个 summary.
3. 在 Turn Memory 中也加入这个 summary.

### 设计细节

#### llm output 的具体格式

原来的 output 格式

```
{
  "action": <ACTION_OBJECT>,
  "reason": "<SHORT_REASON>",
  "plan": "<SHORT_PLAN>"
}
```
本次的改动：

v0.5 在顶层新增 `action_summary`，用于**一句话说明本次 action 实际做了什么**，避免 memory 里只剩下 `choice_index=0` 这类不可读信息。

要求（STRICT）：

- **严格 JSON**：只输出一个 JSON object；不要输出 markdown/code fence；不要在 JSON 前后输出任何文字。
- **严格 top-level keys**：必须且只能有 4 个 key：`action` / `action_summary` / `reason` / `plan`（顺序不限；不允许额外 key）。
- **`action_summary` 的定义**：
  - 类型：`string`
  - 形式：**单句**（不包含换行；不要用列表/多句）
  - 内容：描述 action 的“可读语义”，尽量包含**可辨识实体**（卡牌名/药水名/选项文本/目标等），避免只写索引。
  - 约束：只能基于当前 `STATE` 中可见信息；不要捏造不存在的目标/奖励；不要写“我选择了最好的选项”这类空话。
  - 示例：
    - `CHOOSE`：`"Chose {Choice Name}: Take 125 gold."`
    - `PLAY`：`"Played Bash+ on target 0 to apply Vulnerable."`
    - `POTION`：`"Used Power Potion (slot 1)."` / `"Used Fire Potion (slot 0) on target 2."`
    - `PROCEED`：`"Proceeded to the next room."`

兼容性/回退（实现侧约束）：不兼容旧版本。

新的 output 格式和 spec
```
{
  "action": <ACTION_OBJECT>,
  "action_summary": <ONE_SENTENCE_SUMMARY>,
  "reason": "<SHORT_REASON>",
  "plan": "<SHORT_PLAN>",
}
```

#### Room Memory 的改动

把 `action_summary` 写入 room 级 action history，使得模型在同一 room 内能快速回忆“刚才做了什么”。

- **存储位置**：`room_history`（原 v0.4 已存在）
- **顺序与长度**：保持 v0.4 行为（最新在最前；最多 N 条，当前实现是 10 条）
- **条目 schema（v0.5）**：在 v0.4 `{scene, action, reason, plan}` 基础上新增 `action_summary`

示例：

```json
{
  "scene": "COMBAT_REWARD",
  "action": { "type": "CHOOSE", "choice_index": 0 },
  "action_summary": "Chose option 0: Take 125 gold.",
  "reason": "Take gold first as per general advice; gold is useful for shops and removals.",
  "plan": "After gold, take relic..., then proceed."
}
```

prompt 展示侧：`Room Action History` 仍以 JSON list 形式注入；`last_plan` 继续展示上一轮计划（沿用当前 `**Our Plan from last move:**` 段落即可）。

#### Turn Memory 的改动

把 `action_summary` 写入 COMBAT 场景的 per-turn history，解决“turn 内连续动作”时只看到 `PLAY 1 0` / `END` 但不知道上下文的问题。

- **存储位置**：`turn_history`（原 v0.4 已存在；仅 COMBAT 注入）
- **顺序与长度**：保持 v0.4 行为（最新在最前；最多 15 条）
- **条目 schema（v0.5）**：在现有 `{action, reason, card?}` 基础上新增 `action_summary`
  - `action`：保留程序侧的 display action（例如 `PLAY 1 0` / `END`），便于对照执行命令
  - `action_summary`：同上定义，用一句话解释“这条 action 做了什么”
  - `reason`：保留，便于模型对齐“为何这么做”
  - `card`：若可解析 PLAY 的牌，则保留现有 enrichment（如 `{index,name,uuid}`），帮助模型关联到牌面实体

示例：

```json
{
  "action": "PLAY 1 0",
  "action_summary": "Played Bash+ on target 0 to apply Vulnerable.",
  "reason": "Apply Vulnerable early to amplify damage next turn.",
  "card": { "index": 1, "name": "Bash+", "uuid": "..." }
}
```


### Tech Design

#### Scope / Non-goals

- **Scope（本迭代必须做）**
  - **输出协议升级到 v0.5**：LLM 顶层输出必须为严格 JSON，且 top-level keys **必须且只能**为 `{"action","action_summary","reason","plan"}`。
  - **严格解析与校验**：解析器将 `action_summary` 视为**必需字段**；缺失或类型不符视为 parse/validation error（与上文“不兼容旧版本”一致）。
  - **Memory 写入**
    - `room_history`（跨 scene、同一 room 内）：每条 entry 写入 `action_summary`，用于回忆“上一轮到底做了什么”。
    - `turn_history`（COMBAT only、同一 turn 内）：每条 entry 写入 `action_summary`，用于回忆本 turn 内已执行/建议过的动作语义。
  - **Prompt 注入**：继续通过 `{{var:room_history}}` / `{{var:turn_history}}` 注入（模板结构不变，仅内容 schema 更新）。
  - **可观测性**：trace 的 `instructions_parsed` payload 增加 `action_summary`；GUI history 列表项展示 summary，便于 debug/replay。

- **Non-goals（明确不做）**
  - 不做 v0.4 → v0.5 的兼容解析（缺少 `action_summary` 直接报错；是否重试由 Goal 1 retry 机制决定）。
  - 不保证 `action_summary` 的语义 100% 完美（例如卡牌名/奖励名完全精确）；本迭代只要求结构化存在并显著提升可读性。
  - 不对历史 trace/logs 做迁移回填（只影响新生成记录）。

#### Data Flow（高层数据流）

```mermaid
flowchart TD
  StateReceived[State_Received] --> RenderPrompt[Render_Prompt_v0_5]
  RenderPrompt --> LLM1[LLM_Call]
  LLM1 --> Parse1[Parse_Strict_JSON_v0_5]
  Parse1 --> Validate1[Validate_TopLevel_Keys_And_Types]
  Validate1 --> ValidateAction[Validate_Action_Object]
  ValidateAction -->|OK| Persist[Persist_Memory_And_Trace]
  Persist --> RoomHistory[Update_room_history_action_summary]
  Persist --> TurnHistory[Update_turn_history_action_summary]
  Persist --> Trace[Record_instructions_parsed_action_summary]
  Validate1 -->|FAIL| RetryOrStop[Goal1_Retry_Or_Stop]
  ValidateAction -->|FAIL| RetryOrStop
```

说明：
- 本需求只新增 `action_summary` 的 parse/validation 与持久化；action 的合法性校验仍沿用 v0.4 逻辑（available_commands + action schema + scene-aware 校验）。
- “RetryOrStop” 的策略由 Goal 1 负责（一次性 retry，失败则停止 auto-run 并报错）。

#### Schema（严格约束）

LLM 输出（v0.5）：
- top-level keys：必须且只能为 `action` / `action_summary` / `reason` / `plan`
- `action_summary`：
  - 类型：string
  - 必须非空（`strip()` 后仍非空）
  - 建议约束：不包含换行（若包含换行可直接视为 validation error，避免污染 memory/prompt）

Room Memory（v0.5）：
- entry shape：`{scene, action, action_summary, reason, plan}`
- 顺序：最新在最前
- 截断：最多 10 条（对齐现有实现）

Turn Memory（v0.5，COMBAT only）：
- entry shape：`{action, action_summary, reason, card?}`
  - `action` 为程序侧 display action（例如 `PLAY 1 0` / `END`），用于对照真实执行命令
  - `card?` 保留现有 enrichment（如 `{index,name,uuid}`），帮助模型绑定到牌面实体
- 顺序：最新在最前
- 截断：最多 15 条（对齐现有实现）

#### Error 分类与触发条件（与现有实现对齐）

新增 `action_summary` 后，v0.5 的失败来源包含：

1) **Parse error（结构不合法）**
   - 非 JSON / 夹杂文本 / top-level keys 不等于 `{"action","action_summary","reason","plan"}` 等。

2) **Validation error（语义/协议不合法）**
   - `action_summary` 缺失、不是 string、或为空。
   - 原有 action schema/available_commands 校验失败（沿用 v0.4）。

#### Trace / Logging（可观测性要求）

为了可复盘与定位：
- `instructions_parsed` 的 payload 增加字段 `action_summary`
- 在 GUI 中展示时优先展示 `action_summary`，reason/plan 可折叠展示

#### Implementation touch points（影响文件/落点）

- `prompts/template_v0.4.md`
  - 更新 Output Format（STRICT）章节：top-level keys 改为包含 `action_summary`
  - 补充 `action_summary` 的强约束（必须、单句、非空）

- `suggestion_generator.py`
  - strict JSON 解析：从 v0.4 `{"action","reason","plan"}` 升级为 v0.5 `{"action","action_summary","reason","plan"}`
  - parse 结果对象增加 `action_summary` 字段，并在成功后写入：
    - room_history entry 增加 `action_summary`
    - COMBAT turn_history append 时增加 `action_summary`
  - `TraceRecorder.record_parsed_result(...)` payload 增加 `action_summary`

- `turn_history.py`
  - `TurnHistoryBuffer.append_suggestion(...)` 支持写入 `action_summary`

- tests（最小新增/更新）
  - `tests/test_suggestion_generator.py`：新增用例覆盖 “缺 action_summary → errors 非空”；以及成功解析后 room_history/turn_history entry 包含 `action_summary`

#### Acceptance / Tests（最小验收）

- **协议严格性**
  - 输入：LLM 输出缺少 `action_summary`（旧 v0.4 格式）
  - 期望：parse/validation errors 非空；不会写入 room_history/turn_history；根据 Goal 1 策略触发 retry 或停止。

- **Room Memory 可读性**
  - 连续两轮同一 room 的建议：第二轮 prompt 的 `room_history` 中，第一条 entry 能看到 `action_summary`（不再只看到 `choice_index`）。

- **Turn Memory 可读性（COMBAT）**
  - 同一 turn 内生成多次建议：`turn_history` 最新在最前，且每条包含 `action_summary`；PLAY 情况下仍保留 `card` enrichment。

## Goal 3: 接入 Qwen API

### background

当前 bot 表现不好。具体来说是这样的：

Deepseek 在选卡和战斗阶段都没有表现得很好。
glm 可以 build 出一个很不错的 deck（perfect strike deck），而且打牌也会根据这个 deck 策略打。但是 glm 经常会陷入 infinite loop 的 output 中，导致没办法一直用。
所以要试一试 qwen。

参考：阿里云官方文档（OpenAI 兼容接口）：
- `https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope`

### goal

- 在 `llm_config.json`/GUI 配置中新增 provider：`qwen`。
- 保持强约束：**不引入 provider-specific SDK，不手写 HTTP**；Qwen 仍然只通过 `OpenAI(base_url=..., api_key=...)` 调用。
- 支持：Global 选择 `qwen` + Routing 按 scene 路由到 `qwen`，并可通过 GUI 的 **Test / Test & Save** 做连通性验证。

### Tech Design

#### Scope / Non-goals

- **Scope（本迭代必须做）**
  - `provider` 增加 `qwen`（与 `deepseek/openai/glm` 同级）。
  - Qwen 以 OpenAI-compatible 模式接入：`base_url + api_key + model + (temperature/max_tokens/timeout_seconds)`。
  - GUI：可配置 Qwen 的 API Key，并在 Routing 里选择 `qwen`。

- **Non-goals（明确不做）**
  - 不维护完整的 Qwen 模型列表与动态拉取；模型名允许用户自由输入，GUI 只提供常用默认值/候选项。
  - 不引入 Qwen 的视觉/多模态能力（例如 VL 模型、图片输入）；本项目只用文本 `chat.completions` 形态。

#### Config（约定 / 默认值）

- provider 值：`qwen`
- 默认（可改）：
  - `base_url`（国内）：`https://dashscope.aliyuncs.com/compatible-mode/v1`
  - `base_url`（海外可选）：`https://dashscope-intl.aliyuncs.com/compatible-mode/v1`、`https://dashscope-us.aliyuncs.com/compatible-mode/v1`
  - `model`（候选）：`qwen-turbo` / `qwen-plus` / `qwen-max`

`llm_config.json`（v0.4/v0.5 routing schema）建议形态（示例）：

```json
{
  "provider": "qwen",
  "model": "qwen-plus",
  "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
  "temperature": 0.2,
  "max_tokens": 512,
  "timeout_seconds": 180.0,
  "routing": {
    "COMBAT": { "provider": "qwen", "model": "qwen-plus", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1" },
    "MAP": { "provider": "openai", "model": "gpt-4o-mini", "base_url": "https://api.openai.com/v1" }
  },
  "api_keys": {
    "qwen": "YOUR_DASHSCOPE_API_KEY",
    "openai": "YOUR_OPENAI_KEY"
  }
}
```

说明：
- `api_keys` 用于在 routing 切换 provider 时选择对应密钥（避免把密钥写在 routing entry 里）。
- 环境变量 `STS_LLM_API_KEY` 仍然是最高优先级（但它只有一个值；多 provider 场景推荐用 `api_keys` 存储各 provider key）。

#### UI / Test（验收导向）

- `Configure LLM`（Global tab）
  - Provider 下拉可选择 `Qwen (DashScope)`。
  - Global tab 的 API Keys 区域包含 Qwen 的输入框。
  - 默认 base_url/model 会随 provider 切换（若用户尚未手动改动）。

- `Configure LLM`（Routing tab）
  - 每个 scene 的 Provider 下拉支持选择 `qwen`。
  - `Test` / `Test & Save`：对选定 scene 的 effective config 发起一次极小 prompt 的连通性调用，以“能成功返回”为通过标准。

#### Implementation touch points（影响文件/落点）

- `config.py`
  - `LLMProvider` 增加 `qwen`，并在 `_parse_provider`、`api_keys/provider_api_keys` 的读写逻辑中放行 `qwen`。
- `llm_client.py`
  - `create_llm_client()` 中把 `qwen` 作为 OpenAI-compatible provider，复用 `OpenAIClient` 调用。
- `ui/config_dialog.py`
  - Provider 列表增加 `Qwen (DashScope)`。
  - 默认 `base_url`/`model` 增加 Qwen 值；API Keys 区域增加 Qwen 输入框；routing provider 校验放行 `qwen`。
- tests
  - routing roundtrip 覆盖：scene 路由到 `qwen` 时能够从 `api_keys` 取到对应 key。
  - provider parsing 覆盖：`STS_LLM_PROVIDER=qwen` 可被接受并生效。

#### Acceptance / Tests（最小验收）

- **配置可用性**
  - GUI 能选择 `qwen`，填写 key/base_url/model 后点击 `Test`，得到 “LLM test ok”。\n+
- **路由可用性**
  - `MAP` scene 路由到 `qwen` 时，effective config 的 `provider/model/base_url` 与配置一致，且 API key 来自 `api_keys.qwen`。\n+
- **不破坏现有 provider**
  - 现有 `deepseek/openai/glm` 配置与测试通过（回归保障）。\n*** End Patch**ে 公众号天天中彩票: functions.ApplyPatch  北京pk赛车assistant to=functions.ApplyPatch (commentary)  心博assistant to=functions.ApplyPatch (commentary)  大发快三怎么json