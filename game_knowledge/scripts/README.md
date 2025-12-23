## Scripts

> Note: When running scripts, use the project's venv Python:
> `.\.venv\Scripts\python.exe` (Windows)

### `scrape_wiki_page.py`

Scrape a Slay the Spire Fandom wiki page into the project's raw markdown format
and write it to `game_knowledge/raw_wiki/[Name].md`.

Example:

```bash
.\.venv\Scripts\python.exe game_knowledge/scripts/scrape_wiki_page.py https://slay-the-spire.fandom.com/wiki/Poison
```

Options:
- `--out-dir`: change output directory (default: `game_knowledge/raw_wiki`)
- `--keep-links`: keep hyperlinks as Markdown links
- `--stdout`: print the markdown instead of writing a file

### `scrape_page_list.py`

Scrape a directory-style "page list" page (e.g. Fandom Category pages) into a
simple Markdown list and write it to `game_knowledge/page_list/[Title].md`.

Example (Category:Buffs):

```bash
.\.venv\Scripts\python.exe game_knowledge/scripts/scrape_page_list.py https://slay-the-spire.fandom.com/wiki/Category:Buffs --out-dir game_knowledge/page_list
```

Options:
- `--out-dir`: change output directory (default: `game_knowledge/page_list`)
- `--include-self`: include the "self entry" if present (e.g. `Buffs -> /wiki/Buffs`)
- `--stdout`: print the markdown instead of writing a file

### `scrape_from_page_list.py`

Batch-scrape all pages referenced by a page-list markdown (output of
`scrape_page_list.py`) using the logic in `scrape_wiki_page.py`.

It will:
- Skip URLs already in `game_knowledge/scripts/scraped_pages.json` (prints `WARNING` to stdout)
- Sleep after each page (default **5 seconds**) to reduce the risk of being rate-limited
- Write per-page markdown files into the output directory
- Append successfully scraped URLs to `scraped_pages.json`
- Generate a report markdown with per-URL success/skip/failure + error reason

Example (Buffs list -> scrape each page into `scripts/tmp/`):

```bash
.\.venv\Scripts\python.exe game_knowledge/scripts/scrape_from_page_list.py --page-list game_knowledge/page_list/Buffs.md --out-dir game_knowledge/scripts/tmp --scraped-json game_knowledge/scripts/scraped_pages.json --report Buffs_scrape_report.md
```

Useful options:
- `--sleep-ms`: delay between pages in ms (default: `5000`)
- `--max-pages`: process only the first N items (debug)
- `--report`: report filename (relative paths are written under `--out-dir`)


