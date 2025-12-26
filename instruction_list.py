"""instruction_list.py

Data structures for representing LLM-returned instruction lists (v0.3).

This module defines the InstructionList class, which represents
a parsed sequence of executable commands with validation errors
and stop reason metadata.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class InstructionList:
    """Represents a parsed instruction list from LLM output.

    Attributes:
        commands: List of normalized command strings (one per line).
        stop_reason: Reason why execution should stop (e.g., "END", "ENERGY_EMPTY").
        errors: List of validation/parsing errors. Non-empty means auto-run should not execute.

    Examples:
        >>> il = InstructionList(
        ...     commands=["PLAY 1 0", "POTION use 0", "END"],
        ...     stop_reason="END",
        ...     errors=[]
        ... )
        >>> il.is_valid
        True
    """

    commands: List[str] = field(default_factory=list)
    stop_reason: str | None = None
    errors: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """Check if this instruction list has no validation errors."""
        return len(self.errors) == 0

    def append_error(self, error: str) -> None:
        """Add an error message to the errors list."""
        self.errors.append(error)

    def append_command(self, command: str) -> None:
        """Add a normalized command to the commands list."""
        if command and command.strip():
            self.commands.append(command.strip())


__all__ = ["InstructionList"]

