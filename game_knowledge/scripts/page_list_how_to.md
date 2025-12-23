# Page List Knowledge Collection Guide

本文档描述如何爬取目录类型的页面，例如 “Category 页面” （例如 [Category:Buffs](https://slay-the-spire.fandom.com/wiki/Category:Buffs)），并输出为“Title + list of name: link”的标准 Markdown。

## 目标

- 从 Category 页面获取**条目列表**（页面/词条名称及其链接）
- 输出为一个稳定、可 diff 的 Markdown 列表文件，便于后续批量抓取这些条目页面

## 数据来源

- 示例页面：[Category:Buffs](https://slay-the-spire.fandom.com/wiki/Category:Buffs)

## 输出格式

直接使用页面标题，例如：`Buffs.md`

Markdown 结构：

```markdown
# [Title]

- [Name]: [Link]
- [Name]: [Link]
...
```

说明：
- `# [Title]`：Category 页标题（例如 `Buffs`）
- 列表每一项：`- Name: Link`
  - `Name`：条目显示名称（例如 `Artifact`、`A Thousand Cuts`）
  - `Link`：条目 URL（建议输出绝对地址，便于直接用于下一步爬取）

## 爬虫实现规范

### Step 1: 获取页面内容

1. `GET` 目标 Category URL（例如 `https://slay-the-spire.fandom.com/wiki/Category:Buffs`）
2. 用 HTML parser（例如 BeautifulSoup）解析 DOM

### Step 2: 提取 Title

优先级：

1. `span.mw-page-title-main`（部分页面存在）
2. `h1#firstHeading`（在 Category 页通常稳定存在）

输出规则：
- 取纯文本，去除多余空白

### Step 3: 提取条目列表（Name + Link）

你只需要解析这块 DOM（页面的 “All items / A-Z” 主列表）：

- `div.category-page__members`
  - `div.category-page__members-wrapper`（按首字母分组）
    - `div.category-page__first-char`（分组字母，例如 A/B/C）
    - `ul.category-page__members-for-char`
      - `li.category-page__member`
        - **条目链接**：`a.category-page__member-link`
        - 缩略图区域：`div.category-page__member-left a img`（可忽略，不影响 Name/Link）

#### 推荐 selector（精确到条目链接）

- **主 selector**：`div.category-page__members a.category-page__member-link`
  - 直接拿到条目名称与条目链接，避免抓到缩略图的 `<a>`（它可能导致重复/空文本）

#### 过滤规则（非常重要）

基于 `a.category-page__member-link`，仍建议做这些过滤以保证稳定：

- **跳过空文本**：`a.get_text(strip=True) == ""` 的链接不写入
- **跳过非条目链接**：只保留 `href` 以 `/wiki/` 开头的链接
- **去重**：以 `href` 去重（大小写不敏感）
- **可选：过滤掉“Category 本身”条目**：
  - 例如 Category:Buffs 页面列表里可能包含 `Buffs`（指回 `/wiki/Buffs`）
  - 若你不希望它出现在条目列表中，可过滤：`Name == Title` 或 `href == "/wiki/" + Title.replace(" ", "_")`

#### Link 规范化

- 若 `href` 以 `/wiki/` 开头，输出为绝对链接：
  - `https://slay-the-spire.fandom.com` + `href`
- 若已经是 `http(s)://`，直接使用

### Step 4: 生成 Markdown

输出顺序建议（保证稳定性）：

- **默认**：保持页面出现顺序（按 A/B/C 分组在 DOM 中的自然顺序）+ 去重
- **可选**：按 `Name` 排序（diff 更稳定，但会丢掉页面分组语义）

### Step 5: 质量检查

- [ ] `# Title` 非空
- [ ] 列表项数量 > 0
- [ ] 不包含空 `Name`
- [ ] 链接为绝对 URL 或 `/wiki/...`（推荐绝对 URL）
- [ ] 无明显噪音链接（如 `Special:`、`Help:`、`?action=` 等）

## 示例（Category:Buffs）

页面：[Category:Buffs](https://slay-the-spire.fandom.com/wiki/Category:Buffs)

预期输出片段（示例）：

```markdown
# Buffs

- A Thousand Cuts: https://slay-the-spire.fandom.com/wiki/A_Thousand_Cuts
- Accuracy: https://slay-the-spire.fandom.com/wiki/Accuracy
- Amplify: https://slay-the-spire.fandom.com/wiki/Amplify
- Artifact: https://slay-the-spire.fandom.com/wiki/Artifact
```


