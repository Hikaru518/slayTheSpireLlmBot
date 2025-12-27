"""GUI replay entrypoint (v0.2 T8 mock mode).

This is a convenience runner for testing the GUI without CommunicationMod.
It replays a user-specified list of JSON state files into the GUI at a fixed interval.

Usage (from repo root):
  python run_gui_replay.py debug/state_example_MAP.json debug/state_example_EVENT.json

Notes:
- Does NOT start StdinReaderThread.
- Does NOT send protocol `ready` (stdout is protocol-only; replay mode is local).
- LLM suggestions remain manual trigger via the Refresh button.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import logging
import queue
from pathlib import Path
from typing import Any

from command_history import CommandHistory
from config import BOT_LOG_DIR, get_llm_config, get_llm_routing_config
from knowledge_base import KnowledgeBase
from llm_client import create_llm_client
from logging_config import setup_logging
from prompt_engine import PromptEngine
from state_fields import StateField
from state_store import extract_fields, update_state
from suggestion_generator import SuggestionGenerator
from ui.main_window import MainWindow
from ui.types import ConnectionStatus, HandshakeStatus, StatusBarData


logger = logging.getLogger(__name__)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Slay the Spire LLM Bot - GUI replay runner (no CommunicationMod)"
    )
    p.add_argument(
        "state_files",
        nargs="+",
        help="One or more JSON files containing a single CommunicationMod state dict.",
    )
    p.add_argument(
        "--interval-ms",
        type=int,
        default=800,
        help="Replay interval per state, in milliseconds (default: 800).",
    )
    p.add_argument(
        "--loop",
        action="store_true",
        help="Loop the provided state files forever.",
    )
    return p.parse_args(argv)


def _load_state_file(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except Exception as e:
        raise ValueError(f"Failed to load JSON from {path}: {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"State JSON must be an object: {path}")
    # Best-effort: allow files that wrap state inside {"state": {...}}
    if "state" in data and isinstance(data.get("state"), dict):
        return data["state"]  # type: ignore[return-value]
    return data  # type: ignore[return-value]


def run_gui_replay(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)

    interval_ms = int(args.interval_ms)
    if interval_ms <= 0:
        interval_ms = 200

    files = [Path(x) for x in args.state_files]
    for f in files:
        if not f.exists():
            raise FileNotFoundError(f"State file not found: {f}")

    # Queue for Logs panel (T11)
    log_queue: queue.Queue[str] = queue.Queue()
    setup_logging(log_dir=BOT_LOG_DIR, log_level=logging.DEBUG, log_queue=log_queue)

    # Load knowledge base (v0.2 T1)
    kb = KnowledgeBase()
    try:
        kb.load_all()
    except Exception:
        logger.exception("Knowledge base failed to load (continuing without it)")

    # Shared in-memory history store.
    command_history = CommandHistory()
    window = MainWindow(command_history=command_history)

    # Suggestion generator: enabled only when API key is available (manual refresh).
    suggestion_generator: SuggestionGenerator | None = None
    try:
        llm_cfg = get_llm_config()
        if llm_cfg.api_key:
            client = create_llm_client(llm_cfg)
            routing_cfg = get_llm_routing_config()
            suggestion_generator = SuggestionGenerator(
                prompt_engine=PromptEngine(),
                llm_client=client,
                routing_config=routing_cfg,
                knowledge_base=kb,
                min_interval_seconds=1.0,
            )
            window.set_suggestion_generator(suggestion_generator)
            logger.info(
                "LLM suggestion generator enabled (manual trigger via Refresh)."
            )
        else:
            window.set_suggestion_generator(None)
            logger.info("LLM suggestion generator disabled (no API key).")
    except Exception:
        window.set_suggestion_generator(None)
        logger.exception("Failed to init suggestion generator (continuing without it)")

    # Initial status bar values (replay mode: connected-ish, no handshake).
    connection_state = ConnectionStatus.CONNECTED
    handshake_state = HandshakeStatus.UNKNOWN
    window.status_bar.update_status(
        StatusBarData(
            connection=connection_state,
            handshake=handshake_state,
            last_state_ts="N/A",
            error=None,
        )
    )

    # Pre-load states.
    states = [_load_state_file(p) for p in files]
    idx = 0

    def poll_log_queue() -> None:
        batch: list[str] = []
        try:
            for _ in range(10):
                batch.append(log_queue.get_nowait())
        except queue.Empty:
            pass
        except Exception:
            logger.exception("Unexpected error while consuming log queue")

        if batch:
            window.state_view.logs_panel.append_lines(batch)

        window.after(100, poll_log_queue)

    def poll_suggestion_future() -> None:
        window.poll_suggestion_future()
        window.after(100, poll_suggestion_future)

    def apply_state(state: dict[str, Any]) -> None:
        # Mirror gui_app.poll_state_queue behavior (without stdin thread).
        try:
            rendered = json.dumps(
                state, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            )
        except Exception:
            rendered = str(state)
        logger.info("Replay state update: %s", rendered)

        update_state(state)
        window.state_view.set_state(state)
        extracted = extract_fields(state)
        window.state_fields_view.update_fields(extracted)

        last_state_ts = datetime.now().strftime("%H:%M:%S")
        window.status_bar.update_status(
            StatusBarData(
                connection=connection_state,
                handshake=handshake_state,
                ready_for_command=extracted.get(StateField.READY_FOR_COMMAND),
                in_game=extracted.get(StateField.IN_GAME),
                screen_type=extracted.get(StateField.SCREEN_TYPE),
                last_state_ts=last_state_ts,
                error=extracted.get(StateField.ERROR),
            )
        )
        window.set_current_state(state)

    def replay_step() -> None:
        nonlocal idx
        if not states:
            return
        if idx >= len(states):
            if args.loop:
                idx = 0
            else:
                return
        apply_state(states[idx])
        idx += 1
        window.after(interval_ms, replay_step)

    def on_close() -> None:
        try:
            if suggestion_generator is not None:
                suggestion_generator.shutdown()
        except Exception:
            logger.exception("Failed to shutdown suggestion generator")
        window.destroy()

    window.protocol("WM_DELETE_WINDOW", on_close)
    window.after(100, poll_log_queue)
    window.after(100, poll_suggestion_future)
    window.after(200, replay_step)
    window.mainloop()


if __name__ == "__main__":
    run_gui_replay()
