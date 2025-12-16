"""GUI entrypoint for the v0.1 debug client.

T5 responsibilities:
- Create the state queue
- Start stdin reader thread
- Send initial 'ready' handshake
- Periodically consume latest state and update UI

Run locally (from repo root):
- python run_gui.py

Note:
- This is a convenience entrypoint that *always* runs the GUI.
- The CommunicationMod entrypoint is `main.py` (supports multiple modes).

Note: When run without CommunicationMod, no state will arrive unless you pipe JSON
lines into stdin. The GUI should still start.
"""

from __future__ import annotations

from gui_app import run_gui


if __name__ == "__main__":
    run_gui()
