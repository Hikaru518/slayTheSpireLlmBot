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

import logging
import queue
from typing import Any

from state_store import update_state
from transport import StdinReaderThread, send_ready
from ui.main_window import MainWindow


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

    window = MainWindow()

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
