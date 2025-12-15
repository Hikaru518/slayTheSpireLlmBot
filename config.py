"""Project-wide configuration defaults."""

from __future__ import annotations

from pathlib import Path

# Directory to store command log files.
COMMAND_LOG_DIR: Path = Path("command_logs")
# File name for command log entries. Appended in command_input.
COMMAND_LOG_FILE: str = "commands.log"

# Directory to store bot runtime logs (stderr/file/GUI queue share the same source).
BOT_LOG_DIR: Path = Path("llm_slay_the_spire_log")

__all__ = ["BOT_LOG_DIR", "COMMAND_LOG_DIR", "COMMAND_LOG_FILE"]
