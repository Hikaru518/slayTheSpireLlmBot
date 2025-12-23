"""
Scrape a "page list" directory-style page (e.g. Fandom Category pages) and
render it into a simple Markdown list:

  # Title
  - Name: Link
  - Name: Link

Spec: `game_knowledge/scripts/page_list_how_to.md`
Example: https://slay-the-spire.fandom.com/wiki/Category:Buffs
"""

from __future__ import annotations

import argparse
import html as html_lib
from pathlib import Path
import re
from typing import List, Tuple

import requests
from bs4 import BeautifulSoup, Tag  # type: ignore[import-untyped]


FANDOM_BASE = "https://slay-the-spire.fandom.com"
_RE_WS = re.compile(r"\s+")


def _clean_text(s: str) -> str:
    s = html_lib.unescape(s or "")
    s = s.replace("\u00a0", " ")
    s = _RE_WS.sub(" ", s).strip()
    return s


def _abs_url(href: str) -> str:
    href = (href or "").strip()
    if not href:
        return ""
    if href.startswith("http://") or href.startswith("https://"):
        return href
    if href.startswith("/"):
        return FANDOM_BASE + href
    return href


def _safe_filename(name: str) -> str:
    # Windows-safe filename
    name = (name or "").strip()
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name or "Unknown"


def _extract_title(soup: BeautifulSoup) -> str:
    # page_list_how_to.md priority:
    # 1) span.mw-page-title-main  2) h1#firstHeading
    t = soup.select_one("span.mw-page-title-main") or soup.select_one("h1#firstHeading")
    title = _clean_text(t.get_text(" ", strip=True) if t else "")
    return title or "Unknown"


def _extract_items(soup: BeautifulSoup) -> List[Tuple[str, str]]:
    """
    Extract (name, absolute_url) from:
      div.category-page__members a.category-page__member-link
    """
    items: List[Tuple[str, str]] = []
    seen_href: set[str] = set()

    for a in soup.select("div.category-page__members a.category-page__member-link"):
        if not isinstance(a, Tag):
            continue
        name = _clean_text(a.get_text(" ", strip=True))
        href = (a.get("href") or "").strip()
        if not name:
            continue
        if not href.startswith("/wiki/"):
            continue
        key = href.strip().lower()
        if key in seen_href:
            continue
        seen_href.add(key)
        items.append((name, _abs_url(href)))

    return items


def _maybe_filter_self_link(
    *, title: str, items: List[Tuple[str, str]], include_self: bool
) -> List[Tuple[str, str]]:
    """Optionally drop the entry that points to the title page itself (common on Category pages)."""
    if include_self:
        return items
    title_norm = title.strip()
    title_slug = title_norm.replace(" ", "_")
    self_suffix = f"/wiki/{title_slug}"
    out: List[Tuple[str, str]] = []
    for name, url in items:
        if name == title_norm and url.endswith(self_suffix):
            continue
        out.append((name, url))
    return out


def render_markdown(*, title: str, items: List[Tuple[str, str]]) -> str:
    lines: List[str] = [f"# {title}", ""]
    for name, url in items:
        lines.append(f"- {name}: {url}")
    return "\n".join(lines).rstrip() + "\n"


def scrape_page_list(
    url: str, *, include_self: bool = False, timeout_s: int = 30
) -> Tuple[str, List[Tuple[str, str]]]:
    headers = {
        "User-Agent": "slayTheSpireLlmBot/0.1 (+https://github.com/; page-list-scraper)",
        "Accept-Language": "en-US,en;q=0.9",
    }
    resp = requests.get(url, headers=headers, timeout=timeout_s)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    title = _extract_title(soup)
    items = _extract_items(soup)
    items = _maybe_filter_self_link(title=title, items=items, include_self=include_self)
    return title, items


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Scrape a Fandom Category page to a simple Markdown list."
    )
    ap.add_argument(
        "url",
        help="Category page URL, e.g. https://slay-the-spire.fandom.com/wiki/Category:Buffs",
    )
    ap.add_argument(
        "--out-dir",
        default=str(Path("game_knowledge") / "page_list"),
        help="Output directory (default: game_knowledge/page_list)",
    )
    ap.add_argument(
        "--include-self",
        action="store_true",
        help='Include the "self" entry (e.g. Buffs -> /wiki/Buffs) if present.',
    )
    ap.add_argument("--stdout", action="store_true", help="Print markdown to stdout.")
    args = ap.parse_args()

    title, items = scrape_page_list(args.url, include_self=bool(args.include_self))
    md = render_markdown(title=title, items=items)

    if args.stdout:
        print(md)
        return 0

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / (_safe_filename(title) + ".md")
    out_path.write_text(md, encoding="utf-8", newline="\n")
    print(f"Wrote: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


