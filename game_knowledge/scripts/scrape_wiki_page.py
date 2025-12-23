"""
Scrape a Slay the Spire Fandom wiki page and render it into the project's
raw markdown knowledge format.

Spec source: `game_knowledge/scripts/game_knowledge_how_to.md`
Example page: https://slay-the-spire.fandom.com/wiki/Poison

Usage:
  python game_knowledge/scripts/scrape_wiki_page.py https://slay-the-spire.fandom.com/wiki/Poison
  python game_knowledge/scripts/scrape_wiki_page.py https://slay-the-spire.fandom.com/wiki/Weak --out-dir game_knowledge/raw_wiki
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import html as html_lib
import os
from pathlib import Path
import re
from typing import Iterable, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup, Tag  # type: ignore[import-untyped]


FANDOM_BASE = "https://slay-the-spire.fandom.com"


_RE_FOOTNOTE = re.compile(r"\[\d+\]")
_RE_WS = re.compile(r"\s+")
_RE_NUM_PARENS = re.compile(r"(\d)\s+\((\d)")


def _clean_text(s: str) -> str:
    s = html_lib.unescape(s or "")
    s = s.replace("\u00a0", " ")
    s = _RE_FOOTNOTE.sub("", s)
    s = _RE_NUM_PARENS.sub(r"\1(\2", s)  # normalize `5 (7)` -> `5(7)`
    s = _RE_WS.sub(" ", s).strip()
    return s


def _heading_text(tag: Tag) -> str:
    headline = tag.select_one(".mw-headline")
    if headline is not None:
        return _clean_text(headline.get_text(" ", strip=True))
    # remove edit links if present
    for edit in tag.select(".mw-editsection"):
        edit.decompose()
    return _clean_text(tag.get_text(" ", strip=True))


def _is_noise_block(tag: Tag) -> bool:
    # Skip common wiki noise.
    noise_ids = {"toc"}
    noise_classes = {
        "toc",
        "mw-references-wrap",
        "references",
        "navbox",
        "portable-infobox",
        "printfooter",
    }
    if tag.get("id") in noise_ids:
        return True
    classes = set(tag.get("class") or [])
    if classes.intersection(noise_classes):
        return True
    return False


def _abs_url(href: str) -> str:
    href = (href or "").strip()
    if not href:
        return href
    if href.startswith("http://") or href.startswith("https://"):
        return href
    if href.startswith("/"):
        return FANDOM_BASE + href
    return href


def _render_inline(tag: Tag, *, keep_links: bool, keep_bold: bool = False) -> str:
    """Render tag content as plain text (optionally keep links and bold as markdown)."""
    parts: List[str] = []

    def img_alt(t: Tag) -> str:
        alt = (t.get("alt") or "").strip()
        return _clean_text(alt)

    def walk(node) -> None:
        if isinstance(node, str):
            parts.append(node)
            return
        if not isinstance(node, Tag):
            return

        if node.name == "br":
            parts.append("\n")
            return

        if node.name == "img":
            alt = img_alt(node)
            if alt:
                parts.append(alt)
            return

        if keep_bold and node.name in ("b", "strong"):
            txt = _clean_text(node.get_text(" ", strip=True))
            if txt:
                parts.append(f"**{txt}**")
            return

        if node.name == "a":
            txt = _clean_text(node.get_text(" ", strip=True))
            if not txt:
                # Links that wrap only an image are common in icon tables.
                img = node.find("img")
                if isinstance(img, Tag):
                    txt = img_alt(img)
            href = _abs_url(node.get("href") or "")
            if keep_links and txt and href:
                parts.append(f"[{txt}]({href})")
            else:
                parts.append(txt)
            return

        # default: recurse
        for child in node.children:
            walk(child)

    walk(tag)
    return _clean_text("".join(parts)).replace(" \n ", "\n").strip()


def _list_to_md(list_tag: Tag, *, keep_links: bool, indent: int = 0) -> List[str]:
    ordered = list_tag.name == "ol"
    lines: List[str] = []
    idx = 1
    for li in list_tag.find_all("li", recursive=False):
        # Render li's direct text excluding nested lists.
        nested_lists = li.find_all(["ul", "ol"], recursive=False)
        for nl in nested_lists:
            nl.extract()

        bullet = f"{idx}." if ordered else "-"
        text = _render_inline(li, keep_links=keep_links)
        if text:
            lines.append(("  " * indent) + f"{bullet} {text}")

        # Render nested lists after.
        for nl in nested_lists:
            lines.extend(_list_to_md(nl, keep_links=keep_links, indent=indent + 1))

        idx += 1
    return lines


def _table_to_md(table: Tag, *, keep_links: bool) -> List[str]:
    """Convert tables into markdown.

    Strategy:
    - If it's a consistent 2-col key/value table -> render as '- key: value'
    - Otherwise -> render a pipe table with header separator.
    """

    def esc_cell(s: str) -> str:
        s = (s or "").replace("|", "\\|").strip()
        # avoid multiline cells in markdown tables
        s = s.replace("\n", "<br>")
        return s

    def render_cell(cell: Tag) -> str:
        return esc_cell(_render_inline(cell, keep_links=keep_links, keep_bold=True))

    def row_cells(tr: Tag) -> List[str]:
        cells = tr.find_all(["th", "td"], recursive=False)
        return [render_cell(c) for c in cells]

    lines: List[str] = []
    rows = [tr for tr in table.find_all("tr") if isinstance(tr, Tag)]
    if not rows:
        return lines

    parsed = [row_cells(tr) for tr in rows]
    parsed = [r for r in parsed if any(c for c in r)]
    if not parsed:
        return lines

    # If all rows are exactly 2 cells and first cell is "label-ish", prefer bullet kv.
    if all(len(r) == 2 for r in parsed):
        kv_lines: List[str] = []
        for k, v in parsed:
            k2 = (k or "").rstrip(":").strip()
            v2 = (v or "").strip()
            if k2 and v2:
                kv_lines.append(f"- {k2}: {v2}")
        if kv_lines:
            return kv_lines

    # Markdown pipe table
    col_count = max(len(r) for r in parsed)
    norm_rows: List[List[str]] = [r + [""] * (col_count - len(r)) for r in parsed]

    header = norm_rows[0]
    # Some tables have a blank top-left header cell; that's fine.
    lines.append("| " + " | ".join(header) + " |")
    lines.append("| " + " | ".join(["---"] * col_count) + " |")
    for r in norm_rows[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return lines


def _render_tabbed_tables(container: Tag, *, keep_links: bool) -> List[str]:
    """Render Fandom tabbed content blocks (wds-tabs) as markdown."""
    lines: List[str] = []

    labels = [
        _clean_text(el.get_text(" ", strip=True))
        for el in container.select(".wds-tabs__tab-label")
    ]
    panels = list(container.select(".wds-tab__content"))

    # Pair by index; if labels are missing, still render panels.
    for i, panel in enumerate(panels):
        label = labels[i] if i < len(labels) and labels[i] else f"Tab {i + 1}"
        if label:
            lines.append(f"### {label}")
            lines.append("")

        # Render any tables inside the panel (in DOM order)
        for tbl in panel.find_all("table"):
            if not isinstance(tbl, Tag):
                continue
            tlines = _table_to_md(tbl, keep_links=keep_links)
            if tlines:
                lines.extend(tlines)
                lines.append("")

    while lines and lines[-1] == "":
        lines.pop()
    return lines


@dataclass
class ScrapedPage:
    name: str
    lead_paragraphs: List[str]
    overview_blocks: List[Tuple[str, str]]  # (label, value)
    body_lines: List[str]
    categories: List[str]

    def to_markdown(self) -> str:
        lines: List[str] = []
        lines.append(f"# {self.name}")
        lines.append("")
        for p in self.lead_paragraphs:
            if p.strip():
                lines.append(p.strip())
                lines.append("")

        lines.append("## Overview")
        lines.append("")
        if self.overview_blocks:
            for label, value in self.overview_blocks:
                if label:
                    # Keep ":" if label already has it (common: "Description:")
                    lines.append(f"### {label}")
                else:
                    lines.append("### Overview")
                lines.append(value if value else "")
                lines.append("")
        # If no overview blocks, still keep a blank line after the header
        # (avoids `## Overview` immediately followed by body content).

        # Body
        for ln in self.body_lines:
            lines.append(ln)

        # Categories (append only if body didn't already include it)
        if self.categories and not any(
            ln.strip().lower() == "## categories" for ln in self.body_lines
        ):
            lines.append("")
            lines.append("## Categories")
            lines.append("")
            lines.append("Categories: " + ", ".join(self.categories))
        lines.append("")

        # normalize excessive blank lines
        out: List[str] = []
        blank = 0
        for ln in lines:
            if ln.strip() == "":
                blank += 1
                if blank <= 1:
                    out.append("")
            else:
                blank = 0
                out.append(ln.rstrip())

        return "\n".join(out).strip() + "\n"


def _extract_title(soup: BeautifulSoup) -> str:
    t = soup.select_one("span.mw-page-title-main")
    if t is None:
        t = soup.select_one("h1#firstHeading")
    title = _clean_text(t.get_text(" ", strip=True) if t else "")
    return title or "Unknown"


def _find_content_root(soup: BeautifulSoup) -> Tag:
    root = soup.select_one("#mw-content-text .mw-parser-output")
    if root is None:
        raise RuntimeError(
            "Could not find content root: #mw-content-text .mw-parser-output"
        )
    return root


def _extract_lead_paragraphs(
    content_root: Tag, *, keep_links: bool
) -> Tuple[List[str], List[Tag]]:
    """Return (lead_paragraph_texts, tags_used).

    Rule: collect all non-empty <p> paragraphs that appear BEFORE the first <h2>
    in the main content flow. This corresponds to "二级标题之外的所有段落".
    """
    paras: List[str] = []
    used: List[Tag] = []

    for child in content_root.children:
        if not isinstance(child, Tag):
            continue
        if _is_noise_block(child):
            continue

        # Stop when we enter the first section.
        if child.name == "h2":
            break

        if child.name != "p":
            continue

        txt = _render_inline(child, keep_links=keep_links)
        # Heuristic: skip paragraphs that look like infobox/metadata leakage.
        lowered = txt.lower()
        if (
            "stacking behavior" in lowered
            and "type" in lowered
            and "description" in lowered
        ):
            continue
        if txt:
            paras.append(txt)
            used.append(child)

    return paras, used


def _extract_overview_aside(
    content_root: Tag, *, keep_links: bool
) -> Tuple[List[Tuple[str, str]], Optional[Tag]]:
    # Fandom pages usually use <aside class="portable-infobox">, but it may not be a direct child.
    aside = content_root.select_one(
        "aside.portable-infobox"
    ) or content_root.select_one("aside")
    if aside is None:
        return [], None

    blocks: List[Tuple[str, str]] = []

    def norm_label(label: str) -> str:
        l = _clean_text(label)
        key = l.strip().lower().rstrip(":")
        if key == "description":
            return "Description:"
        if key == "type":
            return "Type"
        if key == "stacking behavior":
            return "Stacking Behavior"
        return l

    # Fandom portable infobox style: data rows.
    items = aside.select(".pi-item.pi-data") or aside.select("[data-source]")
    for item in items:
        label_tag = item.select_one(".pi-data-label") or item.select_one(
            "h3.pi-data-label"
        )
        value_tag = item.select_one(".pi-data-value") or item.select_one(
            "div.pi-data-value"
        )
        raw_label = (
            label_tag.get_text(" ", strip=True)
            if label_tag
            else (item.get("data-source") or "")
        )
        label = norm_label(raw_label)
        value = _render_inline(value_tag if value_tag else item, keep_links=keep_links)
        if label or value:
            blocks.append((label, value))

    # Fallback if the page's aside doesn't have data-source blocks.
    if not blocks:
        txt = _render_inline(aside, keep_links=keep_links)
        if txt:
            blocks.append(("Overview", txt))

    return blocks, aside


def _render_body(
    content_root: Tag, *, keep_links: bool, skip_tags: Iterable[Tag]
) -> List[str]:
    skip_ids = {id(t) for t in skip_tags if t is not None}
    lines: List[str] = []
    ignored_h2_sections = {"update history"}
    skipping_h2_section = False

    def add_paragraph(text: str) -> None:
        text = _clean_text(text)
        if text:
            lines.append(text)
            lines.append("")

    for child in content_root.children:
        if not isinstance(child, Tag):
            continue
        if id(child) in skip_ids:
            continue
        if _is_noise_block(child):
            continue

        if child.name == "h2":
            h = _heading_text(child)
            if h:
                # Skip whole sections we don't care about (until next h2).
                if h.strip().lower() in ignored_h2_sections:
                    skipping_h2_section = True
                    continue

                # End skip mode when reaching a new h2.
                skipping_h2_section = False

                lines.append(f"## {h}")
                lines.append("")
            continue

        # While skipping a whole h2 section, ignore everything until the next h2.
        if skipping_h2_section:
            continue

        if child.name == "h3":
            h = _heading_text(child)
            if h:
                lines.append(f"### {h}")
                lines.append("")
            continue

        if child.name == "p":
            add_paragraph(_render_inline(child, keep_links=keep_links))
            continue

        if child.name in ("ul", "ol"):
            ls = _list_to_md(child, keep_links=keep_links)
            if ls:
                lines.extend(ls)
                lines.append("")
            continue

        if child.name == "table":
            tbl = _table_to_md(child, keep_links=keep_links)
            if tbl:
                lines.extend(tbl)
                lines.append("")
            continue

        # Sometimes sections are wrapped in divs; handle known structures.
        if child.name == "div":
            if _is_noise_block(child):
                continue

            # Fandom tabbed content (used by Debuff -> Shared Debuffs "Debuffs"/"Sources" tables)
            classes = set(child.get("class") or [])
            if (
                "tabber" in classes
                or child.select_one(".wds-tabs__wrapper") is not None
            ):
                tabbed = _render_tabbed_tables(child, keep_links=keep_links)
                if tabbed:
                    lines.extend(tabbed)
                    lines.append("")
                continue

            for sub in child.find_all(
                ["h2", "h3", "p", "ul", "ol", "table"], recursive=False
            ):
                # Treat as if they were direct children
                if _is_noise_block(sub):
                    continue
                if sub.name == "h2":
                    h = _heading_text(sub)
                    if h:
                        if h.strip().lower() in ignored_h2_sections:
                            skipping_h2_section = True
                            continue

                        skipping_h2_section = False
                        lines.append(f"## {h}")
                        lines.append("")
                elif sub.name == "h3":
                    if skipping_h2_section:
                        continue
                    h = _heading_text(sub)
                    if h:
                        lines.append(f"### {h}")
                        lines.append("")
                elif sub.name == "p":
                    if skipping_h2_section:
                        continue
                    add_paragraph(_render_inline(sub, keep_links=keep_links))
                elif sub.name in ("ul", "ol"):
                    if skipping_h2_section:
                        continue
                    ls = _list_to_md(sub, keep_links=keep_links)
                    if ls:
                        lines.extend(ls)
                        lines.append("")
                elif sub.name == "table":
                    if skipping_h2_section:
                        continue
                    tbl = _table_to_md(sub, keep_links=keep_links)
                    if tbl:
                        lines.extend(tbl)
                        lines.append("")
            continue

        # Fallback: ignore unknown blocks (to avoid dumping navboxes/images etc).
        continue

    # trim trailing blank line markers
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def scrape_page(
    url: str, *, keep_links: bool = False, timeout_s: int = 30
) -> ScrapedPage:
    headers = {
        "User-Agent": "slayTheSpireLlmBot/0.1 (+https://github.com/; knowledge-scraper)",
        "Accept-Language": "en-US,en;q=0.9",
    }
    resp = requests.get(url, headers=headers, timeout=timeout_s)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    name = _extract_title(soup)
    root = _find_content_root(soup)

    # Extract overview first, then remove it from DOM so it can't pollute paragraph/body extraction.
    overview_blocks, aside_tag = _extract_overview_aside(root, keep_links=keep_links)
    if aside_tag is not None:
        aside_tag.extract()

    lead_paragraphs, lead_tags = _extract_lead_paragraphs(root, keep_links=keep_links)
    for t in lead_tags:
        try:
            t.extract()
        except Exception:
            pass

    body_lines = _render_body(root, keep_links=keep_links, skip_tags=[])

    # Categories from wiki category links (normalized list).
    categories: List[str] = []

    def add_cat(txt: str) -> None:
        t = _clean_text(txt)
        if not t:
            return
        # de-dup case-insensitively but keep original casing
        if any(c.lower() == t.lower() for c in categories):
            return
        categories.append(t)

    # Newer Fandom skin: categories shown near page header
    # Example:
    # <div class="page-header__categories">
    #   <span class="page-header__categories-in">in:</span>
    #   <a ...>Game Mechanics</a>
    # </div>
    header_cats = soup.select_one("div.page-header__categories")
    if header_cats is not None:
        for a in header_cats.select("a"):
            add_cat(a.get_text(" ", strip=True))

    # Older MediaWiki category block (often not present in Fandom HTML)
    cat_root = soup.select_one("#mw-normal-catlinks ul") or soup.select_one(
        "div.catlinks ul"
    )
    if cat_root is not None:
        for a in cat_root.select("li a"):
            add_cat(a.get_text(" ", strip=True))

    return ScrapedPage(
        name=name,
        lead_paragraphs=lead_paragraphs,
        overview_blocks=overview_blocks,
        body_lines=body_lines,
        categories=categories,
    )


def _safe_filename(name: str) -> str:
    # Windows-safe filename
    name = name.strip()
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name or "Unknown"


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Scrape a Slay the Spire Fandom wiki page to Markdown."
    )
    ap.add_argument(
        "url", help="Page URL, e.g. https://slay-the-spire.fandom.com/wiki/Poison"
    )
    ap.add_argument(
        "--out-dir",
        default=str(Path("game_knowledge") / "raw_wiki"),
        help="Output directory (default: game_knowledge/raw_wiki)",
    )
    ap.add_argument(
        "--keep-links", action="store_true", help="Keep hyperlinks as Markdown links."
    )
    ap.add_argument(
        "--stdout",
        action="store_true",
        help="Print markdown to stdout instead of writing a file.",
    )
    args = ap.parse_args()

    page = scrape_page(args.url, keep_links=bool(args.keep_links))
    md = page.to_markdown()

    if args.stdout:
        print(md)
        return 0

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = _safe_filename(page.name) + ".md"
    out_path = out_dir / filename
    out_path.write_text(md, encoding="utf-8", newline="\n")
    print(f"Wrote: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
