"""command_executor.py (v0.3 T5)

Pure command executor for instruction lists in auto-run mode.

This executor:
- Sends commands one by one from an InstructionList
- Waits for new state after each command (60s timeout)

Stop condition checking is NOW delegated to the LLM (not this executor).
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import queue
import time
from typing import Callable, Dict, Any, Optional

from instruction_list import InstructionList

logger = logging.getLogger(__name__)


def _safe_int(value: Any, default: int = 0) -> int:
    """Safely convert value to int with default fallback."""
    try:
        return int(value) if value is not None else default
    except (ValueError, TypeError):
        return default


@dataclass
class ExecutionResult:
    """Result of executing an instruction list.

    Attributes:
        commands_executed: Number of commands actually sent.
        stop_reason: Why execution stopped.
        last_state: The last state received.
        error: Any error that occurred during execution.
    """
    commands_executed: int = 0
    stop_reason: str = ""
    last_state: Dict[str, Any] | None = None
    error: str | None = None


class CommandExecutor:
    """Executes instruction lists in auto-run mode.

    This executor:
    - Sends commands one by one from an InstructionList
    - Waits for new state after each command (60s timeout)

    NOTE: Stop condition checking is delegated to the LLM.
    The LLM should place commands that cause state changes as the last command.
    This executor simply executes all commands and waits after each.
    """

    def __init__(
        self,
        send_command_fn: Callable[[str], None],
        get_state_fn: Callable[[], Dict[str, Any] | None],
        state_timeout_seconds: float = 60.0,
    ):
        """Initialize CommandExecutor.

        Args:
            send_command_fn: Function to send a command to stdout.
            get_state_fn: Function to get current state (blocking or None).
            state_timeout_seconds: How long to wait for state after each command (default 60s).
        """
        self._send_command = send_command_fn
        self._get_state = get_state_fn
        self._state_timeout = state_timeout_seconds

    def execute(
        self,
        instruction_list: InstructionList,
        initial_state: Dict[str, Any],
    ) -> ExecutionResult:
        """Execute an instruction list starting from initial state.

        Args:
            instruction_list: Parsed instruction list to execute.
            initial_state: State before execution begins.

        Returns:
            ExecutionResult with statistics and reason for stopping.
        """
        result = ExecutionResult()

        # Validate instruction list before execution
        if not instruction_list.is_valid:
            result.error = f"Instruction list has validation errors: {instruction_list.errors}"
            result.stop_reason = "VALIDATION_ERROR"
            return result

        if not instruction_list.commands:
            result.stop_reason = "NO_COMMANDS"
            return result

        result.last_state = initial_state
        commands_to_execute = instruction_list.commands[:]

        # Execute commands one by one
        for idx, command in enumerate(commands_to_execute):
            logger.info(
                f"Executing command {idx + 1}/{len(commands_to_execute)}: {command}"
            )

            # Send command
            try:
                self._send_command(command)
            except Exception as e:
                logger.exception(f"Failed to send command '{command}'")
                result.error = f"Failed to send command: {e}"
                result.stop_reason = "SEND_ERROR"
                return result

            result.commands_executed += 1

            # Wait for new state
            new_state = self._wait_for_state()
            if new_state is None:
                logger.warning(f"Timeout waiting for state after command '{command}'")
                result.error = "Timeout waiting for new state"
                result.stop_reason = "STATE_TIMEOUT"
                return result

            result.last_state = new_state

        # All commands executed successfully
        result.stop_reason = instruction_list.stop_reason or "ALL_COMMANDS_EXECUTED"
        return result

    def _wait_for_state(self) -> Dict[str, Any] | None:
        """Wait for a new state update (with timeout).

        This is a blocking call that waits for state to change.
        Assumes _get_state() will return None until a new state arrives.

        Returns:
            New state dict, or None if timeout occurred.
        """
        start_time = time.time()

        while time.time() - start_time < self._state_timeout:
            state = self._get_state()
            if state is not None and isinstance(state, dict):
                return state

            # Small sleep to avoid busy loop
            time.sleep(0.1)

        logger.warning(f"Timeout waiting for state after {self._state_timeout}s")
        return None


__all__ = [
    "CommandExecutor",
    "ExecutionResult",
    "_wait_for_state",
]
