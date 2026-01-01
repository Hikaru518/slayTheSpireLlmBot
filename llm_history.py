"""LLM parsed-result history utilities.

Keeps in-memory history of parsed LLM suggestion results (v0.3 strict JSON payload).
This is intentionally per-run only (not trace-backed) and UI-friendly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class LLMHistoryRecord:
    timestamp: datetime
    scene: str
    payload: dict[str, Any]


class LLMHistory:
    """In-memory parsed-result history with simple append + read."""

    def __init__(self) -> None:
        self._records: list[LLMHistoryRecord] = []

    def add_record(
        self, *, timestamp: datetime, scene: str, payload: dict[str, Any]
    ) -> None:
        if not isinstance(timestamp, datetime):
            raise TypeError("timestamp must be a datetime")
        if not isinstance(scene, str):
            raise TypeError("scene must be a string")
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dict")

        sc = scene.strip().upper()
        if not sc:
            sc = "UNKNOWN"

        self._records.append(
            LLMHistoryRecord(timestamp=timestamp, scene=sc, payload=dict(payload))
        )

    def get_history(self, limit: int) -> list[LLMHistoryRecord]:
        if limit <= 0:
            return []
        # Newest first
        return list(reversed(self._records[-limit:]))


__all__ = ["LLMHistory", "LLMHistoryRecord"]

