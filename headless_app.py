"""Headless runner (v0.1 placeholder).

This module is intentionally minimal. It exists to keep the project structure
future-proof for a real AI bot loop (without Tk GUI).

Current behavior:
- Configure logging (stderr + file)
- Start stdin reader thread
- Send `ready` handshake
- Consume latest state updates
- When `ready_for_command` is true and `WAIT` is available, send `WAIT 100`
  as a keep-alive/no-op command so CommunicationMod continues to stream states.
"""

from __future__ import annotations

import logging
import queue
import time
from typing import Any

from config import BOT_LOG_DIR
from config import get_trace_enabled, get_trace_runs_dir
from knowledge_base import KnowledgeBase
from logging_config import setup_logging
from trace_recorder import TraceRecorder, create_trace_run
from transport import StdinReaderThread, send_command, send_ready, set_trace_recorder


logger = logging.getLogger(__name__)


def _has_wait(available: Any) -> bool:
    if not isinstance(available, list):
        return False
    for item in available:
        if isinstance(item, str) and item.strip().lower() == "wait":
            return True
    return False


def run_headless() -> None:
    setup_logging(log_dir=BOT_LOG_DIR, log_level=logging.INFO, log_queue=None)

    # v0.3 T1: Structured trace (default enabled). Anchor under repo root `trace_runs/`.
    trace: TraceRecorder | None = None
    if get_trace_enabled():
        try:
            trace = TraceRecorder(create_trace_run(get_trace_runs_dir()), enabled=True)
        except Exception:
            trace = None
            logger.exception(
                "Failed to initialize trace recorder (continuing without it)"
            )
    try:
        set_trace_recorder(trace)
    except Exception:
        logger.exception("Failed to set trace recorder in transport")

    # Load knowledge base (v0.2 T1). This is logging-only and does not affect stdout protocol.
    try:
        KnowledgeBase().load_all()
    except Exception:
        logger.exception("Knowledge base failed to load (continuing without it)")

    state_queue: queue.Queue[dict[str, Any]] = queue.Queue()
    reader = StdinReaderThread(state_queue)
    reader.start()

    send_ready()

    logger.info("Running in headless mode (placeholder).")

    try:
        while True:
            latest: dict[str, Any] | None = None
            try:
                # Block a bit to avoid a busy loop when idle.
                latest = state_queue.get(timeout=0.5)
                # Drain to newest.
                while True:
                    latest = state_queue.get_nowait()
            except queue.Empty:
                latest = None
            except Exception:
                logger.exception("Unexpected error while consuming state queue")
                latest = None

            if latest is None:
                continue

            ready_for_command = latest.get("ready_for_command")
            available_commands = latest.get("available_commands")

            logger.info(
                "Headless received state: ready_for_command=%s available_commands=%s",
                ready_for_command,
                available_commands,
            )

            # Keep-alive/no-op command: ask CommunicationMod to keep sending states.
            # Only send if the mod indicates it's ready for a command.
            if ready_for_command is True and _has_wait(available_commands):
                try:
                    send_command("WAIT 100")
                except Exception:
                    logger.exception("Failed to send headless keep-alive command")
                    # If stdout is broken, likely nothing else we can do.
                    time.sleep(0.5)

    except KeyboardInterrupt:
        logger.info("Headless mode interrupted, shutting down.")
    finally:
        try:
            reader.stop()
        except Exception:
            logger.exception("Failed to stop stdin reader thread")


__all__ = ["run_headless"]
