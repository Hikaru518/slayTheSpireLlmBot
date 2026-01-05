"""
Convert the Slay the Spire reference CSV (All Monsters - Non-Boss) into the
project's monsters JSON format.

Spec:
  - game_knowledge/raw_knowledge/monsters_non_boss_mapping_spec.md

Typical usage (validate only):
  .\.venv\Scripts\python.exe game_knowledge/scripts/convert_monsters_csv_to_json.py --check

Write JSON:
  .\.venv\Scripts\python.exe game_knowledge/scripts/convert_monsters_csv_to_json.py --out-json game_knowledge/enemies/monsters_non_boss.json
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

DEFAULT_IN_CSV = REPO_ROOT / "game_knowledge" / "raw_knowledge" / "Slay the Spire Reference A0.csv"
DEFAULT_OUT_JSON = REPO_ROOT / "game_knowledge" / "enemies" / "monsters_non_boss.json"

_RE_VARIANT_LABEL = re.compile(r"^\(.*\)$")
_MOVE_HEADERS = [f"Move {i}" for i in range(1, 7)]


@dataclass
class _Block:
    base_name: str
    name: str
    hp_range: List[int]
    move_names: List[str]  # len=6; may contain empty strings
    move_desc: List[str] = field(default_factory=lambda: [""] * 6)  # len=6
    notes: List[str] = field(default_factory=list)
    enemy_strategy: str = ""
    details_consumed: bool = False


def _is_blank_row(row: Sequence[str]) -> bool:
    return all((c or "").strip() == "" for c in row)


def _is_variant_label(text: str) -> bool:
    text = (text or "").strip()
    return bool(text) and bool(_RE_VARIANT_LABEL.fullmatch(text))


def _safe_get(row: Sequence[str], idx: int) -> str:
    if idx < 0:
        return ""
    if idx >= len(row):
        return ""
    return row[idx] or ""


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


def _parse_hp_range(text: str) -> List[int]:
    text = (text or "").strip()
    if not text:
        raise ValueError("HP is empty")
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


def _find_header_index(headers: Sequence[str], name: str) -> int:
    for i, h in enumerate(headers):
        if (h or "").strip() == name:
            return i
    return -1


def _load_csv_rows(path: Path) -> List[List[str]]:
    # Excel-exported CSVs may be UTF-8 with BOM, so use utf-8-sig.
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        return [list(r) for r in reader]


def convert_monsters_csv_to_json(in_csv: Path) -> Dict[str, dict]:
    rows = _load_csv_rows(in_csv)
    if not rows:
        raise ValueError(f"CSV is empty: {in_csv}")

    headers = rows[0]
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
    current: Optional[_Block] = None

    def finalize() -> None:
        nonlocal current
        if current is None:
            return
        key = current.name
        if key in out:
            raise ValueError(f"Duplicate monster key/name: {key!r}")

        skills: List[dict] = []
        for i, move_name in enumerate(current.move_names):
            move_name = (move_name or "").strip()
            if not move_name:
                continue
            desc = (current.move_desc[i] or "").strip()
            skills.append({move_name: {"description": desc}})

        out[key] = {
            "name": current.name,
            "hp_range": current.hp_range,
            "skills": skills,
            "notes": current.notes,
            "enemy_strategy": current.enemy_strategy,
        }
        current = None

    # Start scanning from row 2 (1-indexed), i.e. rows[1:].
    for row_idx, row in enumerate(rows[1:], start=2):
        if _is_blank_row(row):
            continue

        raw_name = _safe_get(row, 0).strip()

        # Special case: variant label row e.g. "(Hard Version)" used as details row.
        if raw_name and _is_variant_label(raw_name):
            if current is None:
                raise ValueError(f"Variant label row with no active block at CSV line {row_idx}")
            if current.details_consumed:
                raise ValueError(
                    f"Variant label row after details already consumed at CSV line {row_idx}"
                )
            # Rename the current monster and treat this row as the details row.
            current.name = f"{current.base_name} {raw_name}".strip()
            # Fill move descriptions
            for i, move_name in enumerate(current.move_names):
                if not (move_name or "").strip():
                    continue
                current.move_desc[i] = _safe_get(row, idx_moves[i]).strip()
            # Notes cell in this row (rare, but supported)
            current.notes.extend(_split_notes_cell(_safe_get(row, idx_notes)))
            current.details_consumed = True
            continue

        # Header row: monster name in col0.
        if raw_name:
            finalize()

            hp_range = _parse_hp_range(_safe_get(row, idx_hp))
            move_names = [_safe_get(row, idx_moves[i]).strip() for i in range(6)]
            notes = _split_notes_cell(_safe_get(row, idx_notes))
            enemy_strategy = _safe_get(row, idx_ai).strip()

            current = _Block(
                base_name=raw_name,
                name=raw_name,
                hp_range=hp_range,
                move_names=move_names,
                notes=notes,
                enemy_strategy=enemy_strategy,
            )
            continue

        # From here: raw_name is empty => details row or continuation row.
        if current is None:
            # If the file starts with junk/blank blocks, ignore, otherwise be strict.
            if _has_payload(row, payload_idxs):
                raise ValueError(f"Row has payload but no active monster block at CSV line {row_idx}")
            continue

        if not _has_payload(row, payload_idxs):
            continue

        if not current.details_consumed:
            # Details row: fill move descriptions in one shot.
            for i, move_name in enumerate(current.move_names):
                if not (move_name or "").strip():
                    continue
                current.move_desc[i] = _safe_get(row, idx_moves[i]).strip()
            current.notes.extend(_split_notes_cell(_safe_get(row, idx_notes)))
            current.details_consumed = True
            continue

        # Continuation rows: append any non-empty cell from Move1..6/Notes/AI as separate notes.
        for i in payload_idxs:
            cell = _safe_get(row, i).strip()
            if not cell:
                continue
            current.notes.append(cell)

    finalize()
    return out


def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Convert the Monsters (Non-Boss) reference CSV into monsters JSON."
    )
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

    data = convert_monsters_csv_to_json(in_csv)

    if args.check:
        print(f"OK: parsed {len(data)} monsters from {in_csv}")
        return 0

    dumped = json.dumps(data, ensure_ascii=False, indent=4) + "\n"
    if args.stdout:
        sys.stdout.write(dumped)
        return 0

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(dumped, encoding="utf-8")
    print(f"Wrote {len(data)} monsters to {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

