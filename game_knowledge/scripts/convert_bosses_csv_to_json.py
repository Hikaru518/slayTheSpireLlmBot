"""
Convert the Slay the Spire reference CSV (Bosses) into the project's monsters JSON format.

Input example:
  - game_knowledge/raw_knowledge/Slay the Spire Reference Boss A0.csv

Notes about this CSV:
  - Some rows are "group headers" (e.g. "Awakened One", "Donu and Deca") that
    provide notes/context for subsequent stage/child rows.
  - Some bosses have explicit stages/modes (e.g. "Stage 1", "Stage 2",
    "Offensive Mode", "Defensive Mode", "Enraged (below 50% HP)").
    We output these as separate entries using the key/name:
      "<ParentBoss> - <StageName>"

Typical usage (validate only):
  .\.venv\Scripts\python.exe game_knowledge/scripts/convert_bosses_csv_to_json.py --check

Write JSON:
  .\.venv\Scripts\python.exe game_knowledge/scripts/convert_bosses_csv_to_json.py --out-json game_knowledge/enemies/bosses_a0.json
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys
from typing import Dict, List, Optional, Sequence


SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent.parent

DEFAULT_IN_CSV = REPO_ROOT / "game_knowledge" / "raw_knowledge" / "Slay the Spire Reference Boss A0.csv"
DEFAULT_OUT_JSON = REPO_ROOT / "game_knowledge" / "enemies" / "bosses_a0.json"

_MOVE_HEADERS = [f"Move {i}" for i in range(1, 7)]
_RE_STAGE_LIKE = re.compile(r"^(Stage\s+\d+|.*\bMode\b.*|Enraged\b.*)$")


@dataclass
class _Entry:
    name: str
    hp_range: List[int]
    move_names: List[str]  # len=6; may contain empty strings
    move_desc: List[str] = field(default_factory=lambda: [""] * 6)  # len=6
    notes: List[str] = field(default_factory=list)
    enemy_strategy: str = ""
    details_consumed: bool = False


def _is_blank_row(row: Sequence[str]) -> bool:
    return all((c or "").strip() == "" for c in row)


def _safe_get(row: Sequence[str], idx: int) -> str:
    if idx < 0:
        return ""
    if idx >= len(row):
        return ""
    return row[idx] or ""


def _find_header_index(headers: Sequence[str], name: str) -> int:
    for i, h in enumerate(headers):
        if (h or "").strip() == name:
            return i
    return -1


def _split_notes_cell(text: str) -> List[str]:
    text = (text or "").strip()
    if not text:
        return []
    if "\n" in text:
        parts = [p.strip() for p in text.splitlines()]
    elif ";" in text:
        parts = [p.strip() for p in text.split(";")]
    else:
        parts = [text]
    return [p for p in parts if p]


def _parse_hp_range(text: str) -> Optional[List[int]]:
    text = (text or "").strip()
    if not text:
        return None
    if "-" in text:
        a, b = text.split("-", 1)
        return [int(a.strip()), int(b.strip())]
    v = int(text)
    return [v, v]


def _has_payload(row: Sequence[str], idxs: Sequence[int]) -> bool:
    for i in idxs:
        if _safe_get(row, i).strip():
            return True
    return False


def _load_csv_rows(path: Path) -> List[List[str]]:
    # Excel-exported CSVs may be UTF-8 with BOM, so use utf-8-sig.
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        return [list(r) for r in reader]


def convert_bosses_csv_to_json(in_csv: Path) -> Dict[str, dict]:
    rows = _load_csv_rows(in_csv)
    if not rows:
        raise ValueError(f"CSV is empty: {in_csv}")

    headers = rows[0]
    idx_name = _find_header_index(headers, "Monster Name")
    if idx_name < 0:
        idx_name = 0
    idx_hp = _find_header_index(headers, "HP")
    idx_notes = _find_header_index(headers, "Notes")
    idx_ai = _find_header_index(headers, "AI")
    idx_moves = [_find_header_index(headers, h) for h in _MOVE_HEADERS]

    if idx_hp < 0 or idx_notes < 0 or idx_ai < 0 or any(i < 0 for i in idx_moves):
        raise ValueError(
            "Missing required headers. Need: HP, Notes, AI, and Move 1..6. "
            f"Found: {headers}"
        )

    payload_idxs = [*idx_moves, idx_notes, idx_ai]

    out: Dict[str, dict] = {}
    current_entry: Optional[_Entry] = None

    # Parent context (for grouped/staged bosses)
    parent_name: Optional[str] = None
    parent_notes: List[str] = []
    parent_hp_range: Optional[List[int]] = None

    def finalize_entry() -> None:
        nonlocal current_entry
        if current_entry is None:
            return
        key = current_entry.name
        if key in out:
            raise ValueError(f"Duplicate boss key/name: {key!r}")

        skills: List[dict] = []
        for i, move_name in enumerate(current_entry.move_names):
            move_name = (move_name or "").strip()
            if not move_name:
                continue
            desc = (current_entry.move_desc[i] or "").strip()
            skills.append({move_name: {"description": desc}})

        out[key] = {
            "name": current_entry.name,
            "hp_range": current_entry.hp_range,
            "skills": skills,
            "notes": current_entry.notes,
            "enemy_strategy": current_entry.enemy_strategy,
        }
        current_entry = None

    def start_entry(name: str, hp: Optional[List[int]], move_names: List[str], notes: List[str], ai: str) -> None:
        nonlocal current_entry
        finalize_entry()
        if hp is None:
            raise ValueError(f"Entry {name!r} has no HP and no inherited HP context")
        current_entry = _Entry(
            name=name,
            hp_range=hp,
            move_names=move_names,
            notes=notes,
            enemy_strategy=ai,
        )

    for row_idx, row in enumerate(rows[1:], start=2):
        if _is_blank_row(row):
            continue

        raw_name = _safe_get(row, idx_name).strip()
        raw_hp = _safe_get(row, idx_hp).strip()
        row_hp = _parse_hp_range(raw_hp)
        row_move_names = [_safe_get(row, idx_moves[i]).strip() for i in range(6)]
        row_notes = _split_notes_cell(_safe_get(row, idx_notes))
        row_ai = _safe_get(row, idx_ai).strip()

        stage_like = bool(raw_name) and bool(_RE_STAGE_LIKE.match(raw_name))
        has_moves_or_ai_or_notes = bool(row_ai) or bool(row_notes) or any(m.strip() for m in row_move_names)

        # New "named row"
        if raw_name:
            # Stage/mode rows belong to current parent if present.
            if stage_like or (parent_name is not None and row_hp is None and has_moves_or_ai_or_notes):
                if parent_name is None:
                    raise ValueError(f"Stage/mode row {raw_name!r} has no parent at CSV line {row_idx}")
                entry_name = f"{parent_name} - {raw_name}".strip()
                entry_hp = row_hp if row_hp is not None else parent_hp_range
                entry_notes = [*parent_notes, *row_notes]
                start_entry(entry_name, entry_hp, row_move_names, entry_notes, row_ai)
                continue

            # Otherwise, treat as a parent/boss/child entity row.
            # Update parent context to this entity (even if it's a minion like Bronze Orb).
            parent_name = raw_name
            if row_hp is not None:
                parent_hp_range = row_hp
            parent_notes = row_notes[:]  # reset to this row's notes

            # Some rows are pure group headers (no HP, no moves, no AI): keep as parent context only.
            if row_hp is None and not has_moves_or_ai_or_notes:
                # e.g. "Donu and Deca"
                finalize_entry()
                continue

            # If row has no HP but has notes only (e.g. "Awakened One" group header),
            # keep context and do not emit an entry.
            if row_hp is None and has_moves_or_ai_or_notes and not any(m.strip() for m in row_move_names) and not row_ai:
                finalize_entry()
                continue

            # Emit a normal entry for this named row (HP required).
            start_entry(raw_name, row_hp, row_move_names, row_notes, row_ai)
            continue

        # Empty-name rows: details row or continuation row for the current_entry.
        if current_entry is None:
            # If this row has payload but no active entry, treat it as malformed.
            if _has_payload(row, payload_idxs):
                raise ValueError(f"Row has payload but no active entry at CSV line {row_idx}")
            continue

        if not _has_payload(row, payload_idxs):
            continue

        if not current_entry.details_consumed:
            # Details row: fill move descriptions.
            for i, move_name in enumerate(current_entry.move_names):
                if not (move_name or "").strip():
                    continue
                current_entry.move_desc[i] = _safe_get(row, idx_moves[i]).strip()
            # Notes cell in details row (if any)
            current_entry.notes.extend(_split_notes_cell(_safe_get(row, idx_notes)))
            current_entry.details_consumed = True
            continue

        # Continuation rows: append any non-empty cell from Move1..6/Notes/AI as notes.
        for i in payload_idxs:
            cell = _safe_get(row, i).strip()
            if not cell:
                continue
            current_entry.notes.append(cell)

    finalize_entry()
    return out


def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Convert boss reference CSV into bosses JSON.")
    p.add_argument(
        "--in-csv",
        type=Path,
        default=DEFAULT_IN_CSV,
        help=f"Input CSV path (default: {DEFAULT_IN_CSV.as_posix()})",
    )
    p.add_argument(
        "--out-json",
        type=Path,
        default=DEFAULT_OUT_JSON,
        help=f"Output JSON path (default: {DEFAULT_OUT_JSON.as_posix()})",
    )
    p.add_argument(
        "--stdout",
        action="store_true",
        help="Print JSON to stdout instead of writing a file.",
    )
    p.add_argument(
        "--check",
        action="store_true",
        help="Parse and validate only; do not write output.",
    )
    return p.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    in_csv: Path = args.in_csv
    out_json: Path = args.out_json

    data = convert_bosses_csv_to_json(in_csv)
    if args.check:
        print(f"OK: parsed {len(data)} boss entries from {in_csv}")
        return 0

    dumped = json.dumps(data, ensure_ascii=False, indent=4) + "\n"
    if args.stdout:
        sys.stdout.write(dumped)
        return 0

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(dumped, encoding="utf-8")
    print(f"Wrote {len(data)} boss entries to {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

