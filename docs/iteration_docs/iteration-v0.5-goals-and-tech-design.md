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

1. 我希望如果出现了这种错误，不再停止 llm auto run. 我们给它一次重试的机会。具体来说，我们把 prompt 重新发送 llm，但是在最后加上我们的错误信息，并要求它修复错误。我们就用多轮对话的方式进行告诉 llm 历史信息，并加上我们新的请求。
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