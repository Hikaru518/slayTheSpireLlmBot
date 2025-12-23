# Game Knowledge Collection Guide

本文档描述如何从 Slay the Spire Wiki 收集游戏知识并格式化为项目可用的知识库文件。

## 目标

1. 从 [Slay the Spire Wiki](https://slay-the-spire.fandom.com/wiki/Slay_the_Spire_Wiki) 收集游戏数据
2. 将数据格式化为标准化的 Markdown 文件
3. 存储到 `game_knowledge/` 目录下，供 AI 玩家使用

## 数据来源

- **主站**: https://slay-the-spire.fandom.com/wiki/Slay_the_Spire_Wiki
- **示例页面**: https://slay-the-spire.fandom.com/wiki/Poison

## 输出格式规范

### 文件命名

- 文件名：`[Name].md`（使用原 Wiki 页面名称，一般在 <span class="mw-page-title-main"> 中）
- 示例：`Poison.md`, `Weak.md`, `Vulnerable.md`
- 存储位置：`game_knowledge/raw_wiki` 目录

### Markdown 结构模板

参考 `game_knowledge/example_poison.md`，标准格式如下：

```markdown
# [Name]

（这里是页面里的第一个段落内容）

## 第一个二级标题：Overview

（这里是页面中的表格的内容，一般是 #mw-content-text > div.mw-content-ltr.mw-parser-output > aside）

## 其它的标题

请按照网页中的内容进行分类，分为二级/三级标题等。

## 爬虫实现指南

### 步骤 1: 获取页面内容

1. 访问目标 Wiki 页面（如 https://slay-the-spire.fandom.com/wiki/Poison）
2. 解析 HTML 内容，提取相关信息

### 步骤 2: 数据提取要点

以页面 DOM 为准，按“标题 / 首段 / Overview(aside) / 正文结构 / Categories”五类提取：

- **Title（用于文件名与 `# [Name]`）**：
  - **优先**：`span.mw-page-title-main` 的文本
  - **备选**：`h1#firstHeading` 的文本
- **首段（用于标题下的描述段落）**：
  - 在 `#mw-content-text > .mw-parser-output` 内，提取**第一个 `h2` 之前的所有非空 `<p>` 段落**（跳过空段、目录、提示框、引用脚注等）
  - 这些段落会按原顺序写在 `# [Name]` 与 `## Overview` 之间
- **Overview（用于第一个二级标题：Overview）**：
  - 选择 `aside.portable-infobox`（优先；Fandom 常见 infobox）
  - 回退：任意 `aside`
  - 提取规则：
    - 保留 aside 内部的 **label/value** 结构（常见为字段名 + 字段值）
    - 对于值中的链接，保留可读文本（可选：用 Markdown 链接保留 href）
    - 对于多值字段（列表），用 `, ` 或 markdown 列表表示（优先与 `example_poison.md` 一致）
- **正文结构（用于“其它的标题”）**：
  - 从 `#mw-content-text > .mw-parser-output` 中按顺序遍历节点，转换下列结构：
    - `h2` → `##`（二级标题）
    - `h3` → `###`（三级标题）
    - `ul/ol` → markdown 列表
    - `p` → 段落（合并多余空行）
    - `table` → 渲染为 **Markdown 表格**（pipe table），并尽量保留单元格格式（例如 `<b>` → `**...**`）
      - 特例：如果表格稳定为 2 列 key/value，则可渲染为 `- key: value` 列表（更紧凑）
    - `div` → 浅层处理其直接子节点（`h2/h3/p/ul/ol/table`）
    - **tabbed blocks（重要）**：如果遇到 `div.tabber` 或包含 `.wds-tabs__wrapper` 的结构（Fandom tabs），需要把每个 tab 的内容写出来（例如 `### Debuffs` / `### Sources` + 对应表格）
  - **忽略/跳过**：
    - 脚注引用、目录、编辑提示、图片画廊、导航框等与知识无关内容
    - `## Update History` 整段（从该 h2 开始一直跳过到下一个 h2）
- **Categories（用于文末 `## Categories`）**：
  - **优先**：页面顶部分类区 `div.page-header__categories a`（忽略 `span.page-header__categories-in` 的 `in:`）
    - 典型结构：
      - `<div class="page-header__categories"> ... <a>Game Mechanics</a> ... </div>`
  - **回退**：旧版分类块（如果存在）：
    - `#mw-normal-catlinks ul li a`
    - `div.catlinks ul li a`
  - 提取规则：
    - 类目名取链接文本（例如 `Silent`, `Debuffs`）
    - 去重（大小写不敏感），保持原始大小写输出

### 步骤 3: 数据格式化

将抽取到的数据统一清洗并对齐 `example_poison.md` 的风格：

- **文本清洗**：
  - 统一空白：连续空格/换行压缩为单个空格或单行空行
  - 去除脚注标记（如 `[1]` 这类引用编号）
  - 保留游戏术语原文（如 Poison / Debuff / Block 等），避免自行翻译导致对不上卡牌/遗物名称
- **图标/图片处理**：
  - 如果单元格/链接只有 `<img>`（常见于表格 Icon 列），使用 `img[alt]` 的文本作为输出（避免出现空白 Icon）
- **数值规范**：
  - Wiki 常见写法 `5 (7)` / `5(7)` 统一为 `5(7)`
  - 对“次数 x 数值”（如 `3 x 3(4)`）保持原写法，保证可读且与 Wiki 对齐
- **标题规范**：
  - 标题文本保持与 Wiki 一致（去掉多余的 `[edit]` 等）
  - Overview 固定为第一个 `## Overview`（即使 Wiki 里未严格按顺序，也将 aside 内容放到这里）

### 步骤 4: 生成 Markdown

生成文件 `game_knowledge/raw_wiki/[Name].md`，并确保输出稳定（同一页面多次爬取 diff 最小）：

- **顺序固定**：
  - `# [Name]`
  - 首段（第一个 `h2` 之前的所有 `<p>` 段落）
  - `## Overview` + aside 内容
  - 之后按 Wiki 正文 `h2/h3/...` 的出现顺序输出
- **aside 输出建议格式**（示例形态，实际字段随页面变化）：
  - `### Description:` / `### Type` / `### Stacking Behavior` 等字段用 `###`，字段值紧随其后（与 `example_poison.md` 对齐）
  - 未识别的字段保持为 `### {FieldName}` + 值，避免丢信息
- **链接处理**：
  - 默认只保留可读文本；如需要保留链接，使用 Markdown 链接格式（参考 Fandom：`https://slay-the-spire.fandom.com/...`）
  - Wiki 主站参考：[Slay the Spire Wiki](https://slay-the-spire.fandom.com/wiki/Slay_the_Spire_Wiki)

### 步骤 5: 质量检查

- [ ] 文件名与 `# [Name]` 一致（来自 `span.mw-page-title-main`）
- [ ] 标题下方至少存在 1 段“首段描述段落”（来自第一个 `h2` 前的 `<p>`）
- [ ] 存在 `## Overview`，且其内容来自页面 `aside`（若页面无 aside，则 Overview 可留空但必须保留标题）
- [ ] 标题层级正确：`h2 → ##`，`h3 → ###`，无跳级或乱序
- [ ] 无明显噪音：目录、脚注列表、导航框、图片墙等未被写入
- [ ] 纯文本可读：不存在残留 HTML 标签/实体（如 `&nbsp;`）
- [ ] 若页面存在 `div.page-header__categories`，则输出必须包含 `## Categories` 且形如 `Categories: A, B, C`
- [ ] 若页面存在 tabbed blocks（`div.tabber` / `.wds-tabs__wrapper`），其 tab 内容与表格应被完整写入
- [ ] 若页面存在 `## Update History`，该段内容不应出现在输出中

## 示例：Poison 页面

页面：`https://slay-the-spire.fandom.com/wiki/Poison`

- **Name**：Poison（来自 `span.mw-page-title-main`）
- **首段**：页面内容区的第一个 `<p>`（描述 Poison 的触发时机与效果）
- **Overview**：页面 `aside` 中的 Description / Type / Stacking Behavior 等字段
- **正文**：按 Wiki 的 `h2/h3` 顺序输出（例如 “Effects that add Poison / Effects that take advantage of Poison / Other Interactions” 等）
- **Categories**：来自 `div.page-header__categories a`，例如 `Categories: Silent, Debuffs`


