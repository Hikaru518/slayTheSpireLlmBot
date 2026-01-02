"""GUI runner (v0.1).

This module contains the Tk-based GUI startup flow. It is used by:
- `main.py --mode gui` (CommunicationMod entrypoint)
- `run_gui.py` (local convenience entrypoint)
"""

from __future__ import annotations

from datetime import datetime
import json
import logging
import queue
from typing import Any

from config import BOT_LOG_DIR
from config import get_llm_config, get_llm_routing_config
from config import get_trace_enabled, get_trace_runs_dir
from knowledge_base import KnowledgeBase
from llm_client import create_llm_client
from logging_config import setup_logging
from prompt_engine import PromptEngine
from suggestion_generator import SuggestionGenerator
from state_fields import StateField
from state_store import extract_fields, update_state
from trace_recorder import TraceRecorder, create_trace_run
from transport import StdinReaderThread, send_ready, set_trace_recorder
from ui.main_window import MainWindow
from ui.config_dialog import ConfigDialog
from ui.types import ConnectionStatus, HandshakeStatus, StatusBarData


logger = logging.getLogger(__name__)


def run_gui() -> None:
    # Queue for Logs panel (T11)
    log_queue: queue.Queue[str] = queue.Queue()
    # Queue for LLM streaming output displayed in the LLM suggestion panel.
    llm_stream_queue: queue.Queue[tuple[str, str]] = queue.Queue()

    # Configure logging: stderr + file + GUI queue.
    setup_logging(log_dir=BOT_LOG_DIR, log_level=logging.DEBUG, log_queue=log_queue)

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
    # Hook trace into protocol command sender (covers all stdout commands).
    try:
        set_trace_recorder(trace)
    except Exception:
        logger.exception("Failed to set trace recorder in transport")

    # Load knowledge base (v0.2 T1). This is logging-only and does not affect stdout protocol.
    kb = KnowledgeBase()
    try:
        kb.load_all()
    except Exception:
        logger.exception("Knowledge base failed to load (continuing without it)")

    # Queue for parsed state dicts (produced by stdin thread, consumed by Tk thread).
    state_queue: queue.Queue[dict[str, Any]] = queue.Queue()

    # Construct GUI first (on main thread).
    window = MainWindow()
    # Provide trace recorder for custom UI/auto-run events (best-effort).
    try:
        window.set_trace_recorder(trace)
    except Exception:
        pass

    # Suggestion generator (v0.2 T4): enabled only when an LLM API key is available.
    suggestion_generator: SuggestionGenerator | None = None

    def rebuild_suggestion_generator() -> None:
        """(Re)create suggestion generator from current config and wire it into the window."""
        nonlocal suggestion_generator
        try:
            # Shutdown old generator (best-effort).
            if suggestion_generator is not None:
                try:
                    suggestion_generator.shutdown()
                except Exception:
                    logger.exception("Failed to shutdown old suggestion generator")
                suggestion_generator = None

            llm_cfg = get_llm_config()
            if llm_cfg.api_key:
                client = create_llm_client(llm_cfg)
                routing_cfg = get_llm_routing_config()

                def on_llm_stream(kind: str, text: str) -> None:
                    # Called from background LLM worker thread; must be thread-safe and non-blocking.
                    try:
                        llm_stream_queue.put_nowait((kind, text))
                    except Exception:
                        pass

                suggestion_generator = SuggestionGenerator(
                    prompt_engine=PromptEngine(),
                    llm_client=client,
                    routing_config=routing_cfg,
                    knowledge_base=kb,
                    min_interval_seconds=1.0,
                    stream_handler=on_llm_stream,
                    trace_recorder=trace,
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
            logger.exception(
                "Failed to initialize LLM suggestion generator (continuing without it)"
            )

    rebuild_suggestion_generator()

    # Configure dialog integration (v0.2 T7)
    config_dialog: ConfigDialog | None = None

    def open_config_dialog() -> None:
        nonlocal config_dialog
        try:
            if config_dialog is not None and config_dialog.winfo_exists():
                try:
                    config_dialog.lift()
                    config_dialog.focus_force()
                except Exception:
                    pass
                return
        except Exception:
            config_dialog = None

        def on_saved(_cfg: Any) -> None:
            # Re-read config and rebuild generator (avoid trusting UI-only state).
            rebuild_suggestion_generator()

        config_dialog = ConfigDialog(window, on_saved=on_saved)

    window.set_llm_configure_callback(open_config_dialog)

    # Start stdin reader thread (background).
    reader = StdinReaderThread(state_queue)
    reader.start()

    # Handshake: must be sent once at startup.
    send_ready()
    handshake_state = HandshakeStatus.READY_SENT

    connection_state = ConnectionStatus.DISCONNECTED
    last_state_ts = "N/A"

    # Initial status bar values.
    window.status_bar.update_status(
        StatusBarData(
            connection=connection_state,
            handshake=handshake_state,
            last_state_ts=last_state_ts,
            error=None,
        )
    )

    def poll_log_queue() -> None:
        # Consume logs in batches to avoid frequent UI updates.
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
        """Poll suggestion future completion (for manual Query LLM button)."""
        window.poll_suggestion_future()
        window.after(100, poll_suggestion_future)

    def poll_llm_stream_queue() -> None:
        """Consume streaming LLM output and update the LLM panel (Tk main thread)."""
        reset = False
        thinking_parts: list[str] = []

        try:
            for _ in range(200):
                kind, text = llm_stream_queue.get_nowait()
                k = (kind or "").strip().lower()
                if k == "reset":
                    reset = True
                    thinking_parts.clear()
                    continue
                if k == "reasoning":
                    if isinstance(text, str) and text:
                        thinking_parts.append(text)
                    continue
        except queue.Empty:
            pass
        except Exception:
            logger.exception("Unexpected error while consuming llm stream queue")

        try:
            if reset:
                window._llm_panel.handle_stream_event("reset", "")
            if thinking_parts:
                window._llm_panel.handle_stream_event(
                    "reasoning", "".join(thinking_parts)
                )
        except Exception:
            logger.exception("Failed to update LLM streaming UI")

        window.after(50, poll_llm_stream_queue)

    def poll_state_queue() -> None:
        latest: dict[str, Any] | None = None

        try:
            # Drain to the last item (keep only latest state).
            while True:
                latest = state_queue.get_nowait()
        except queue.Empty:
            pass
        except Exception:
            logger.exception("Unexpected error while consuming state queue")

        if latest is not None:
            # Log full state JSON to file/stderr for debugging.
            # GUI Logs panel will truncate very long lines (see logging_config.QueueHandler).
            try:
                rendered = json.dumps(
                    latest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                )
            except Exception:
                rendered = str(latest)
            logger.info("Received state update: %s", rendered)

            update_state(latest)
            window.state_view.set_state(latest)
            extracted = extract_fields(latest)
            window.state_fields_view.update_fields(extracted)

            # T6: Reset intent validation flag when new state arrives
            # (allows another validation attempt after STATE retry)
            if suggestion_generator is not None:
                try:
                    suggestion_generator.clear_intent_validation_failed()
                except Exception:
                    logger.exception("Failed to reset intent validation flag")

            # Update top status bar (T7).
            nonlocal connection_state, last_state_ts
            connection_state = ConnectionStatus.CONNECTED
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

            # Update current state for manual LLM query button.
            window.set_current_state(latest)

        # Schedule next poll.
        window.after(100, poll_state_queue)

    def on_close() -> None:
        try:
            reader.stop()
        except Exception:
            logger.exception("Failed to stop stdin reader thread")
        try:
            if suggestion_generator is not None:
                suggestion_generator.shutdown()
        except Exception:
            logger.exception("Failed to shutdown suggestion generator")
        window.destroy()

    window.protocol("WM_DELETE_WINDOW", on_close)

    # Start polling loops.
    window.after(100, poll_log_queue)
    window.after(100, poll_state_queue)
    window.after(100, poll_suggestion_future)
    window.after(50, poll_llm_stream_queue)

    window.mainloop()


__all__ = ["run_gui"]
