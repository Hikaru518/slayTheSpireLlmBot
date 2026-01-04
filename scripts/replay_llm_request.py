"""
Replay a recorded LLM request from pasted trace events (JSONL).

Workflow:
- You paste one or more JSONL event lines (typically: routing_selected + prompt_rendered)
  into stdin.
- This script reconstructs the effective LLM config from routing_selected, loads the
  prompt from prompt_rendered.prompt_path (resolved under --run-dir), then re-sends the
  request via the project's existing llm_client (OpenAI SDK).

Notes:
- API key is read from env only: STS_LLM_API_KEY
- This is a debug utility; it prints to stdout/stderr and saves artifacts under scripts/.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import uuid
from typing import Any, Iterable

# Ensure repo root is importable when running this file directly (sys.path[0] is scripts/).
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from config import LLMConfig  # noqa: E402
from llm_client import (
    create_llm_client,
    extract_first_json_object,
    strip_code_fences,
)  # noqa: E402


@dataclass(frozen=True)
class ReplayConfig:
    provider: str
    model: str
    base_url: str
    temperature: float
    max_tokens: int
    timeout_seconds: float


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Replay an LLM request from pasted trace events (JSONL) via stdin."
    )
    p.add_argument(
        "--routing-json",
        type=str,
        default="",
        help="Direct routing_selected JSON string (PowerShell: wrap in single quotes).",
    )
    p.add_argument(
        "--routing-file",
        type=str,
        default="",
        help="Path to a file containing a routing_selected JSON object (or a JSONL file containing one).",
    )
    p.add_argument(
        "--routing-line",
        type=int,
        default=0,
        help="If --routing-file is JSONL, read routing_selected from this 1-based line number (avoids shell quoting issues).",
    )
    p.add_argument(
        "--run-dir",
        type=str,
        default="",
        help="Trace run directory (e.g. trace_runs/20260104-...-run_xxx). Required if prompt_path is relative.",
    )
    p.add_argument(
        "--prompt-path",
        type=str,
        default="",
        help="Optional override: explicit prompt file path (absolute or relative to --run-dir).",
    )
    p.add_argument(
        "--output-dir",
        type=str,
        default="",
        help="Optional output directory. Default: scripts/replay_outputs/<timestamp>_<shortid>/",
    )
    p.add_argument(
        "--no-stream",
        action="store_true",
        help="Disable streaming to console (still captures full response to files).",
    )
    return p.parse_args(argv)


def _iter_stdin_lines() -> Iterable[str]:
    # Read all stdin; allow multi-line paste.
    data = sys.stdin.read()
    for ln in data.splitlines():
        s = ln.strip()
        if s:
            yield s


def _load_events_from_stdin() -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for i, ln in enumerate(_iter_stdin_lines(), start=1):
        try:
            obj = json.loads(ln)
        except Exception as e:
            raise SystemExit(f"ERROR: stdin line {i} is not valid JSON: {e}")
        if not isinstance(obj, dict):
            raise SystemExit(f"ERROR: stdin line {i} must be a JSON object")
        events.append(obj)
    if not events:
        raise SystemExit(
            "ERROR: no input received on stdin. Paste JSONL lines (routing_selected + prompt_rendered)."
        )
    return events


def _pick_latest_event(
    events: list[dict[str, Any]], *, type_name: str
) -> dict[str, Any] | None:
    for ev in reversed(events):
        if ev.get("type") == type_name:
            return ev
    return None


def _load_routing_selected_from_args(args: argparse.Namespace) -> dict[str, Any] | None:
    """Load routing_selected JSON object from --routing-json or --routing-file (preferred)."""
    rj = str(getattr(args, "routing_json", "") or "").strip()
    rf = str(getattr(args, "routing_file", "") or "").strip()
    rl = getattr(args, "routing_line", 0)
    routing_line = int(rl) if isinstance(rl, int) else 0

    if rj and rf:
        raise SystemExit("ERROR: use only one of --routing-json or --routing-file.")

    if rj:
        try:
            obj = json.loads(rj)
        except Exception as e:
            raise SystemExit(f"ERROR: --routing-json is not valid JSON: {e}")
        if not isinstance(obj, dict):
            raise SystemExit("ERROR: --routing-json must be a JSON object.")
        return obj

    if rf:
        path = Path(rf).expanduser().resolve()
        try:
            text = path.read_text(encoding="utf-8")
        except Exception as e:
            raise SystemExit(f"ERROR: failed to read --routing-file: {path} ({e})")

        # Accept either:
        # - a single JSON object file
        # - a JSONL file containing routing_selected lines (pick the last routing_selected)
        s = text.strip()
        if not s:
            raise SystemExit(f"ERROR: --routing-file is empty: {path}")
        if "\n" in s:
            lines = s.splitlines()

            # If a line number is provided, load that specific line verbatim.
            if routing_line > 0:
                if routing_line < 1 or routing_line > len(lines):
                    raise SystemExit(
                        f"ERROR: --routing-line {routing_line} out of range (file has {len(lines)} lines): {path}"
                    )
                ln = lines[routing_line - 1].strip()
                if not ln:
                    raise SystemExit(
                        f"ERROR: --routing-line {routing_line} is empty/blank: {path}"
                    )
                try:
                    obj = json.loads(ln)
                except Exception as e:
                    raise SystemExit(
                        f"ERROR: --routing-file line {routing_line} is not valid JSON: {e}"
                    )
                if not isinstance(obj, dict):
                    raise SystemExit(
                        f"ERROR: --routing-file line {routing_line} must be a JSON object."
                    )
                if obj.get("type") != "routing_selected":
                    raise SystemExit(
                        f"ERROR: --routing-file line {routing_line} is not type='routing_selected' (got type={obj.get('type')!r})."
                    )
                return obj

            # Otherwise: JSONL scan for the last routing_selected.
            last: dict[str, Any] | None = None
            for i, ln in enumerate(lines, start=1):
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    ev = json.loads(ln)
                except Exception:
                    continue
                if isinstance(ev, dict) and ev.get("type") == "routing_selected":
                    last = ev
            if last is None:
                raise SystemExit(
                    f"ERROR: --routing-file looks like JSONL but contains no routing_selected: {path}"
                )
            return last

        try:
            obj = json.loads(s)
        except Exception as e:
            raise SystemExit(f"ERROR: --routing-file content is not valid JSON: {e}")
        if not isinstance(obj, dict):
            raise SystemExit("ERROR: --routing-file JSON must be an object.")
        if routing_line > 0:
            raise SystemExit(
                "ERROR: --routing-line can only be used when --routing-file is JSONL (multi-line)."
            )
        return obj

    return None


def _require_env_api_key() -> str:
    k = os.getenv("STS_LLM_API_KEY")
    if not isinstance(k, str) or not k.strip():
        raise SystemExit(
            "ERROR: missing env var STS_LLM_API_KEY (required for replay)."
        )
    return k.strip()


def _parse_float(value: Any, *, default: float) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except Exception:
        return default


def _parse_int(value: Any, *, default: int) -> int:
    if value is None:
        return default
    try:
        return int(value)
    except Exception:
        return default


def _build_replay_config_from_routing_selected(ev: dict[str, Any]) -> ReplayConfig:
    provider = ev.get("provider")
    model = ev.get("model")
    base_url = ev.get("base_url")
    payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}

    if not isinstance(provider, str) or not provider.strip():
        raise SystemExit('ERROR: routing_selected event missing "provider"')
    if not isinstance(model, str) or not model.strip():
        raise SystemExit('ERROR: routing_selected event missing "model"')
    if not isinstance(base_url, str) or not base_url.strip():
        raise SystemExit('ERROR: routing_selected event missing "base_url"')

    temperature = _parse_float(payload.get("temperature"), default=0.2)
    max_tokens = _parse_int(payload.get("max_tokens"), default=512)
    timeout_seconds = _parse_float(payload.get("timeout_seconds"), default=180.0)

    return ReplayConfig(
        provider=provider.strip(),
        model=model.strip(),
        base_url=base_url.strip(),
        temperature=temperature,
        max_tokens=max_tokens,
        timeout_seconds=timeout_seconds,
    )


def _resolve_prompt_path(*, run_dir: Path | None, prompt_path: str) -> Path:
    p = Path(prompt_path)
    if p.is_absolute():
        return p
    if run_dir is None:
        raise SystemExit(
            'ERROR: prompt_path is relative but --run-dir was not provided (needed to resolve "blobs/...").'
        )
    return (run_dir / p).resolve()


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception as e:
        raise SystemExit(f"ERROR: failed to read file: {path} ({e})")


def _default_output_dir() -> Path:
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    short = uuid.uuid4().hex[:8]
    return _REPO_ROOT / "scripts" / "replay_outputs" / f"{ts}_{short}"


def _mkdir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _write_text(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _write_json(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _best_effort_parse_json_from_output(raw_text: str) -> dict[str, Any] | None:
    if not isinstance(raw_text, str) or not raw_text.strip():
        return None
    cleaned = strip_code_fences(raw_text)
    # Try whole-string JSON first; else try first JSON object extraction.
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    try:
        return extract_first_json_object(cleaned)
    except Exception:
        return None


def replay_llm_request(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    # Prefer non-stdin mode:
    # - --routing-json / --routing-file provides routing_selected directly
    # - --prompt-path provides prompt path directly
    routing_ev = _load_routing_selected_from_args(args)

    events: list[dict[str, Any]] = []
    if routing_ev is None:
        # Fallback: stdin JSONL mode (legacy).
        events = _load_events_from_stdin()
        routing_ev = _pick_latest_event(events, type_name="routing_selected")
        if routing_ev is None:
            raise SystemExit(
                "ERROR: missing routing_selected. Provide --routing-json/--routing-file, or paste a routing_selected line into stdin."
            )

    prompt_ev = (
        _pick_latest_event(events, type_name="prompt_rendered") if events else None
    )
    prompt_path = str(args.prompt_path or "").strip()
    if not prompt_path:
        if prompt_ev is None:
            raise SystemExit(
                "ERROR: missing prompt. Pass --prompt-path (or paste prompt_rendered into stdin)."
            )
        pp = prompt_ev.get("prompt_path")
        if not isinstance(pp, str) or not pp.strip():
            raise SystemExit('ERROR: prompt_rendered event missing "prompt_path"')
        prompt_path = pp.strip()

    run_dir_s = str(args.run_dir or "").strip()
    run_dir = Path(run_dir_s).resolve() if run_dir_s else None

    resolved_prompt_path = _resolve_prompt_path(
        run_dir=run_dir, prompt_path=prompt_path
    )
    prompt_text = _read_text(resolved_prompt_path)

    api_key = _require_env_api_key()
    rc = _build_replay_config_from_routing_selected(routing_ev)

    out_dir = (
        Path(str(args.output_dir or "").strip()).resolve()
        if str(args.output_dir or "").strip()
        else _default_output_dir()
    )
    _mkdir(out_dir)

    # Save inputs
    if events:
        _write_text(
            out_dir / "events_input.jsonl",
            "\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n",
        )
    else:
        # Non-stdin mode: store routing_selected as a single-line JSONL for consistency.
        _write_text(
            out_dir / "events_input.jsonl",
            json.dumps(routing_ev, ensure_ascii=False) + "\n",
        )
    _write_json(out_dir / "resolved_config.json", asdict(rc))
    _write_text(out_dir / "prompt.md", prompt_text)
    _write_json(
        out_dir / "meta.json",
        {
            "run_dir": str(run_dir) if run_dir else "",
            "prompt_path": str(resolved_prompt_path),
        },
    )

    # Build client config and replay
    cfg = LLMConfig(
        provider=rc.provider.lower(),  # create_llm_client expects supported providers
        api_key=api_key,
        model=rc.model,
        temperature=rc.temperature,
        max_tokens=rc.max_tokens,
        base_url=rc.base_url,
        timeout_seconds=rc.timeout_seconds,
    )

    client = create_llm_client(cfg)

    # Capture raw output (reasoning+content combined by llm_client)
    raw_out: dict[str, str] = {"text": ""}

    def raw_output_handler(text: str) -> None:
        raw_out["text"] = text or ""

    def stream_handler(kind: str, text: str) -> None:
        # Stream to stderr to avoid mixing with the final "output dir" line on stdout.
        # Still safe for copy/paste debugging.
        sys.stderr.write(text)
        sys.stderr.flush()

    use_stream = not bool(args.no_stream)
    if use_stream:
        action, reason = client.generate_suggestion(
            prompt_text,
            stream_handler=stream_handler,
            raw_output_handler=raw_output_handler,
        )
    else:
        action, reason = client.generate_suggestion(
            prompt_text,
            raw_output_handler=raw_output_handler,
        )

    raw_text = raw_out.get("text") or ""
    _write_text(out_dir / "response_raw.txt", raw_text)

    parsed_obj = _best_effort_parse_json_from_output(raw_text)
    _write_json(
        out_dir / "parsed.json",
        {
            "action": action,
            "reason": reason,
            "extracted_json": parsed_obj,
        },
    )

    # Console summary
    print(str(out_dir))
    sys.stderr.write("\n")
    sys.stderr.write(f"Parsed: action={action!r} reason={reason!r}\n")
    sys.stderr.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(replay_llm_request())
