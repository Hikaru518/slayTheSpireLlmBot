"""instruction_list_parser.py

Parser for extracting instruction lists from LLM output (v0.3 T4).

This module handles:
- Extracting command lines from LLM output
- Validating verbs against available_commands
- Ensuring END appears as a separate command
- Handling common drift scenarios (markdown code blocks, mixed text)
"""

from __future__ import annotations

import logging
import re
from typing import List, Tuple

from instruction_list import InstructionList

logger = logging.getLogger(__name__)


def _extract_raw_lines(output: str) -> List[str]:
    """Extract non-empty lines from LLM output, removing common wrappers.

    Handles:
    - Markdown code blocks (```...```)
    - Empty lines
    - Leading/trailing whitespace

    Args:
        output: Raw LLM output string.

    Returns:
        List of non-empty, trimmed lines.
    """
    if not isinstance(output, str):
        return []

    # Remove markdown code block markers if present
    lines = output.split("\n")

    # Track if we're inside a code block
    in_code_block = False
    cleaned_lines: List[str] = []

    for line in lines:
        stripped = line.strip()

        # Check for code block markers
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue

        # Skip empty lines
        if not stripped:
            continue

        # Skip content outside code blocks if we detected them
        if "```" in output and not in_code_block:
            # If we saw code blocks, only keep content inside them
            if in_code_block:
                cleaned_lines.append(stripped)
        else:
            # No code blocks detected, keep all non-empty lines
            cleaned_lines.append(stripped)

    return cleaned_lines


def _command_verb(command: str) -> str:
    """Extract the verb (first token) from a command string.

    Args:
        command: Command string (e.g., "PLAY 1 0", "END").

    Returns:
        Lowercased verb (e.g., "play", "end").
    """
    if not isinstance(command, str):
        return ""

    parts = command.strip().split()
    return parts[0].lower() if parts else ""


def _check_end_alone(command: str) -> bool:
    """Check if END is the sole content of a command line.

    END command must appear alone (e.g., "END" is valid, "END some text" is not).

    Args:
        command: Command string to check.

    Returns:
        True if command is exactly "END" (case-insensitive), False otherwise.
    """
    if not isinstance(command, str):
        return False

    verb = _command_verb(command)
    return verb == "end" and len(command.strip().split()) == 1


def _validate_command(
    command: str, available_commands: List[str], idx: int
) -> Tuple[bool, str]:
    """Validate a single command against available_commands.

    Args:
        command: Command string to validate.
        available_commands: List of available command verbs (from state).
        idx: Index of command in the list (for error messages).

    Returns:
        Tuple of (is_valid, error_message). Empty error_message if valid.
    """
    if not command or not command.strip():
        return False, f"Command at line {idx + 1} is empty"

    verb = _command_verb(command)

    if not verb:
        return False, f"Command at line {idx + 1} has no verb"

    # Normalize available commands for case-insensitive comparison
    available_verbs = {
        cmd.strip().lower() for cmd in available_commands if isinstance(cmd, str)
    }

    if verb not in available_verbs:
        return (
            False,
            f"Command '{command}' (verb='{verb}') is not in available_commands. Available: {sorted(available_verbs)}",
        )

    return True, ""


def parse_instruction_list(
    llm_output: str, available_commands: List[str]
) -> InstructionList:
    """Parse LLM output into an InstructionList with validation.

    Args:
        llm_output: Raw LLM output string.
        available_commands: List of available command verbs from state.

    Returns:
        InstructionList with commands, stop_reason, and any errors found.
        If errors are non-empty, is_valid will be False.
    """
    result = InstructionList()

    if not isinstance(llm_output, str) or not llm_output.strip():
        result.append_error("LLM output is empty or not a string")
        return result

    # Extract command lines
    raw_lines = _extract_raw_lines(llm_output)

    if not raw_lines:
        result.append_error("No valid command lines found in LLM output")
        return result

    # Check if output looks like a single action (old v0.2 format)
    # This is a fallback: if we see JSON format or single action with reason, treat it as one command
    if len(raw_lines) == 1:
        # Check if it's JSON format ({"action": "...", "reason": "..."})
        try:
            import json

            parsed = json.loads(raw_lines[0])
            if isinstance(parsed, dict) and "action" in parsed:
                action = parsed.get("action", "")
                if action:
                    is_valid, error = _validate_command(action, available_commands, 0)
                    if is_valid:
                        result.append_command(action)
                        result.stop_reason = "SINGLE_ACTION"
                    else:
                        result.append_error(error)
                else:
                    result.append_error("JSON format has empty 'action' field")
                return result
        except (json.JSONDecodeError, ValueError):
            # Not JSON, treat as raw command
            pass

    # Process each line as a command
    for idx, line in enumerate(raw_lines):
        command = line.strip()

        # Skip empty lines (should be filtered by _extract_raw_lines, but double-check)
        if not command:
            continue

        # Validate command
        is_valid, error = _validate_command(command, available_commands, idx)
        if not is_valid:
            result.append_error(error)
            continue

        # Check END constraint: must be alone on its line
        if _check_end_alone(command):
            result.append_command(command)
            result.stop_reason = "END"
            # Any commands after END are likely errors
            if idx < len(raw_lines) - 1:
                result.append_error(
                    f"Found commands after END (END must be the last command)"
                )
        else:
            result.append_command(command)

    # If we found an END command, set stop_reason if not already set
    if result.stop_reason is None and any(
        _check_end_alone(cmd) for cmd in result.commands
    ):
        result.stop_reason = "END"

    # If no errors and no explicit stop reason, infer from commands
    if result.is_valid and result.stop_reason is None:
        # Check if the last command is END
        if result.commands and _check_end_alone(result.commands[-1]):
            result.stop_reason = "END"
        else:
            # No explicit stop reason; executor will determine when to stop
            result.stop_reason = "MANUAL_CONTINUE"

    return result


__all__ = ["parse_instruction_list"]

