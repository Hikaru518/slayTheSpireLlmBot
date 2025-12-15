"""Command history utilities.

Keeps in-memory command history and provides simple retrieval.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import List


@dataclass(frozen=True)
class CommandRecord:
    timestamp: datetime
    command: str


class CommandHistory:
    """In-memory command history with simple append + read."""

    def __init__(self) -> None:
        self._records: list[CommandRecord] = []

    def add_command(self, command: str, timestamp: datetime) -> None:
        if not isinstance(command, str):
            raise TypeError("command must be a string")
        if not isinstance(timestamp, datetime):
            raise TypeError("timestamp must be a datetime")
        if not command:
            return
        self._records.append(CommandRecord(timestamp=timestamp, command=command))

    def get_history(self, limit: int) -> List[CommandRecord]:
        if limit <= 0:
            return []
        # Newest first
        return list(reversed(self._records[-limit:]))


__all__ = ["CommandHistory", "CommandRecord"]
