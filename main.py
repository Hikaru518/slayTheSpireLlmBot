"""Main program entrypoint (v0.1).

This file is the *single* entrypoint intended to be launched by CommunicationMod.

Design intent (T13: 主入口整合):
- Keep a stable, unified startup path (`main.py`)
- Allow multiple run modes (GUI now, headless AI bot later)

Protocol rules:
- stdout is protocol-only (handshake + commands)
- logs go to stderr/file (never print debug info to stdout)
"""

from __future__ import annotations

import argparse


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Slay the Spire LLM Bot (v0.1)")
    parser.add_argument(
        "--mode",
        choices=("gui", "headless"),
        default="gui",
        help="Run mode. 'gui' shows the Tk UI; 'headless' runs without UI.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)

    if args.mode == "gui":
        from gui_app import run_gui

        run_gui()
        return

    if args.mode == "headless":
        from headless_app import run_headless

        run_headless()
        return

    raise ValueError(f"Unsupported mode: {args.mode!r}")


if __name__ == "__main__":
    main()


