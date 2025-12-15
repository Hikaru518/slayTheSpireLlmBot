"""GUI entrypoint for the v0.1 debug client.

T5 responsibilities:
- Create the state queue
- Start stdin reader thread
- Send initial 'ready' handshake
- Periodically consume latest state and update UI

Run locally (from repo root):
- python run_gui.py

Note: When run without CommunicationMod, no state will arrive unless you pipe JSON
lines into stdin. The GUI should still start.
"""

from __future__ import annotations

from datetime import datetime
import logging
import queue
from typing import Any

from state_fields import StateField
from state_store import extract_fields, update_state
from transport import StdinReaderThread, send_ready
from ui.main_window import MainWindow
from ui.types import ConnectionStatus, HandshakeStatus, StatusBarData


logger = logging.getLogger(__name__)


def _configure_logging() -> None:
    # Keep protocol channel (stdout) clean; StreamHandler defaults to stderr.
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def main() -> None:
    _configure_logging()

    state_queue: queue.Queue[dict[str, Any]] = queue.Queue()

    reader = StdinReaderThread(state_queue)
    reader.start()

    # Handshake: must be sent once at startup.
    send_ready()
    handshake_state = HandshakeStatus.READY_SENT

    window = MainWindow()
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

    def poll_state_queue() -> None:
        latest: dict[str, Any] | None = None

        try:
            while True:
                latest = state_queue.get_nowait()
        except queue.Empty:
            pass
        except Exception:
            logger.exception("Unexpected error while consuming state queue")

        if latest is not None:
            update_state(latest)
            window.state_view.set_state(latest)
            extracted = extract_fields(latest)
            window.state_fields_view.update_fields(extracted)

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

        # Schedule next poll.
        window.after(100, poll_state_queue)

    def on_close() -> None:
        try:
            reader.stop()
        except Exception:
            logger.exception("Failed to stop stdin reader thread")
        window.destroy()

    window.protocol("WM_DELETE_WINDOW", on_close)

    # Start polling loop.
    window.after(100, poll_state_queue)

    window.mainloop()


if __name__ == "__main__":
    main()
