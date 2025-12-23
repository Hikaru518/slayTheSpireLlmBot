"""
Batch-scrape wiki pages listed in a "page list" markdown file (output of
`scrape_page_list.py`) using `scrape_wiki_page.py`.

Inputs:
  - A markdown file with lines like: "- Name: https://.../wiki/Page"
  - A JSON file storing already-scraped URLs: `scraped_pages.json`

Behavior:
  - If URL is already present in scraped_pages.json:
      - print a WARNING to stdout
      - mark as "skipped" in the report
  - Else:
      - scrape the page and write markdown into output directory
      - on success: append URL to scraped_pages.json
      - on failure: record error in report (do not append)
  - Always generate a report markdown file describing per-URL result.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
import time
from typing import Iterable, List, Optional, Tuple


# Ensure we can import sibling scripts (scrape_wiki_page.py)
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scrape_wiki_page  # type: ignore  # noqa: E402


FANDOM_BASE = "https://slay-the-spire.fandom.com"

_RE_ITEM = re.compile(r"^\s*-\s*(.+?)\s*:\s*(\S+)\s*$")


def _safe_filename(name: str) -> str:
    name = (name or "").strip()
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name or "Unknown"


def _load_scraped_pages(path: Path) -> List[str]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if isinstance(data, list):
        return [str(x) for x in data if isinstance(x, str)]
    return []


def _save_scraped_pages(path: Path, urls: List[str]) -> None:
    path.write_text(
        json.dumps(urls, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
    )


def _parse_page_list_md(path: Path) -> List[Tuple[str, str]]:
    """
    Parse lines like:
      - Name: https://slay-the-spire.fandom.com/wiki/A_Thousand_Cuts
    """
    items: List[Tuple[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = _RE_ITEM.match(line)
        if not m:
            continue
        name = m.group(1).strip()
        url = m.group(2).strip()
        if not name or not url:
            continue
        items.append((name, url))
    return items


def _normalize_url(url: str) -> str:
    url = (url or "").strip()
    if url.startswith("/wiki/"):
        return FANDOM_BASE + url
    return url


@dataclass
class Result:
    name: str
    url: str
    status: str  # success | failed | skipped
    output_file: str = ""
    reason: str = ""


def _render_report(
    *,
    source_list: Path,
    out_dir: Path,
    results: List[Result],
    started_at: float,
) -> str:
    total = len(results)
    ok = sum(1 for r in results if r.status == "success")
    skipped = sum(1 for r in results if r.status == "skipped")
    failed = sum(1 for r in results if r.status == "failed")
    dur_s = max(0.0, time.time() - started_at)

    lines: List[str] = []
    lines.append("# Page List Scrape Report")
    lines.append("")
    lines.append(f"- Source page list: `{source_list.as_posix()}`")
    lines.append(f"- Output dir: `{out_dir.as_posix()}`")
    lines.append(
        f"- Summary: total={total}, success={ok}, skipped={skipped}, failed={failed}, duration_s={dur_s:.1f}"
    )
    lines.append("")
    lines.append("## Results")
    lines.append("")
    lines.append("| Name | URL | Status | Output | Reason |")
    lines.append("| --- | --- | --- | --- | --- |")
    for r in results:
        out = r.output_file or ""
        reason = (r.reason or "").replace("\n", " ").replace("|", "\\|")
        lines.append(f"| {r.name} | {r.url} | {r.status} | {out} | {reason} |")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Batch scrape wiki pages from a page-list markdown file."
    )
    ap.add_argument(
        "--page-list",
        required=True,
        help="Path to page list markdown, e.g. game_knowledge/page_list/Buffs.md",
    )
    ap.add_argument(
        "--out-dir",
        required=True,
        help="Directory to write scraped page markdown files to.",
    )
    ap.add_argument(
        "--scraped-json",
        default=str(Path("game_knowledge") / "scripts" / "scraped_pages.json"),
        help="JSON file storing already-scraped URLs (default: game_knowledge/scripts/scraped_pages.json)",
    )
    ap.add_argument(
        "--report",
        default="scrape_report.md",
        help="Report markdown filename (written under --out-dir unless absolute).",
    )
    ap.add_argument(
        "--sleep-ms",
        type=int,
        default=5000,
        help="Delay between pages in milliseconds (default: 5000ms).",
    )
    ap.add_argument(
        "--max-pages",
        type=int,
        default=0,
        help="If >0, only process first N pages (debug).",
    )
    args = ap.parse_args()

    page_list_path = Path(args.page_list)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    scraped_json = Path(args.scraped_json)

    report_path = Path(args.report)
    if not report_path.is_absolute():
        report_path = out_dir / report_path

    started_at = time.time()

    scraped_urls = _load_scraped_pages(scraped_json)
    scraped_set = {u.strip().lower() for u in scraped_urls if u}

    items = _parse_page_list_md(page_list_path)
    if args.max_pages and args.max_pages > 0:
        items = items[: int(args.max_pages)]

    results: List[Result] = []
    new_scraped: List[str] = []
    total = len(items)

    for idx, (name, raw_url) in enumerate(items, start=1):
        url = _normalize_url(raw_url)
        url_key = url.strip().lower()

        if url_key in scraped_set:
            print(f"WARNING: already scraped, skipping: {url}")
            results.append(
                Result(
                    name=name,
                    url=url,
                    status="skipped",
                    reason="already in scraped_pages.json",
                )
            )
            print(f"progress: {idx}/{total}")
            continue

        try:
            page = scrape_wiki_page.scrape_page(url, keep_links=False)
            md = page.to_markdown()

            out_file = _safe_filename(page.name) + ".md"
            out_path = out_dir / out_file
            out_path.write_text(md, encoding="utf-8", newline="\n")

            results.append(
                Result(name=name, url=url, status="success", output_file=out_path.name)
            )

            new_scraped.append(url)
            scraped_set.add(url_key)
        except Exception as e:
            results.append(
                Result(
                    name=name,
                    url=url,
                    status="failed",
                    reason=f"{type(e).__name__}: {e}",
                )
            )
        finally:
            print(f"progress: {idx}/{total}")
            if args.sleep_ms and args.sleep_ms > 0:
                time.sleep(args.sleep_ms / 1000.0)

    # Persist scraped_pages.json (append successes)
    if new_scraped:
        scraped_urls.extend(new_scraped)
        _save_scraped_pages(scraped_json, scraped_urls)

    report_md = _render_report(
        source_list=page_list_path,
        out_dir=out_dir,
        results=results,
        started_at=started_at,
    )
    report_path.write_text(report_md, encoding="utf-8", newline="\n")
    print(f"Wrote report: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
