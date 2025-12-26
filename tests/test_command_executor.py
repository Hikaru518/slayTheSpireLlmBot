"""Unit tests for CommandExecutor (v0.3 T5).

Tests basic functionality:
- Command execution in order
- Waiting for new state with timeout
- Error handling
"""

import pytest
from unittest.mock import MagicMock, patch

from command_executor import CommandExecutor, ExecutionResult
from instruction_list import InstructionList


class TestCommandExecutor:
    """Test cases for CommandExecutor."""

    def test_execute_single_command(self):
        """Test executing a single command instruction."""
        instruction_list = InstructionList(commands=["PLAY 1 0"], stop_reason=None, errors=[])

        send_mock = MagicMock()
        get_state_mock = MagicMock()

        # Initial state with energy=3
        initial_state = {
            "game_state": {
                "combat_state": {
                    "player": {"energy": 3},
                    "hand": [
                        {"cost": 1, "name": "Strike"},
                        {"cost": 1, "name": "Strike"},
                        {"cost": 1, "name": "Strike"},
                    ]
                }
            }
        }
        # Mock get_state to return initial state, then None (timeout)
        get_state_mock.side_effect = [initial_state, None]

        executor = CommandExecutor(
            send_command_fn=send_mock,
            get_state_fn=get_state_mock,
            state_timeout_seconds=1.0,
        )

        result = executor.execute(instruction_list, initial_state)

        # Verify command was sent
        send_mock.assert_called_once_with("PLAY 1 0")
        assert result.commands_executed == 1
        assert result.error is None

    def test_execute_multiple_commands(self):
        """Test executing multiple command instructions."""
        instruction_list = InstructionList(
            commands=["PLAY 1 0", "PLAY 2 0", "END"],
            stop_reason="END",
            errors=[]
        )

        send_mock = MagicMock()
        get_state_mock = MagicMock()

        # Mock state transitions:
        states_sequence = [
            {
                "game_state": {
                    "combat_state": {
                        "player": {"energy": 3},
                        "hand": [
                            {"cost": 1, "name": "Strike"},
                            {"cost": 1, "name": "Strike"},
                            {"cost": 1, "name": "Strike"},
                        ]
                    }
                }
            },
            {
                "game_state": {
                    "combat_state": {
                        "player": {"energy": 2},
                        "hand": [
                            {"cost": 1, "name": "Strike"},
                            {"cost": 1, "name": "Strike"},
                        ]
                    }
                }
            },
            {
                "game_state": {
                    "combat_state": {
                        "player": {"energy": 0},
                    "hand": [
                            {"cost": 0, "name": "Strike"},
                            {"cost": 0, "name": "Strike"},
                        ]
                    }
                }
            },
        ]

        get_state_mock.side_effect = states_sequence + [None]

        executor = CommandExecutor(
            send_command_fn=send_mock,
            get_state_fn=get_state_mock,
            state_timeout_seconds=1.0,
        )

        result = executor.execute(instruction_list, states_sequence[0])

        # Verify all commands were sent in order
        assert send_mock.call_count == 3
        assert result.commands_executed == 3
        assert send_mock.call_args_list == [
            ("PLAY 1 0",),
            ("PLAY 2 0",),
            ("END",),
        ]
        assert result.last_state == states_sequence[3]

    def test_timeout_behavior(self):
        """Test timeout when waiting for new state."""
        instruction_list = InstructionList(commands=["PLAY 1 0"], stop_reason=None, errors=[])

        send_mock = MagicMock()
        get_state_mock = MagicMock()

        # Return None for all calls (timeout)
        get_state_mock.return_value = None

        executor = CommandExecutor(
            send_command_fn=send_mock,
            get_state_fn=get_state_mock,
            state_timeout_seconds=0.1,  # Very short timeout
        )

        result = executor.execute(instruction_list, {})

        # Should log timeout and stop
        assert result.error == "Timeout waiting for new state"
        assert result.stop_reason == "STATE_TIMEOUT"
        assert result.commands_executed == 0

    def test_invalid_instruction_list(self):
        """Test execution with invalid instruction list."""
        instruction_list = InstructionList(
            commands=["PLAY 1 0"],
            stop_reason="INVALID_COMMAND",
            errors=["Parse error"]
        )

        send_mock = MagicMock()
        get_state_mock = MagicMock()

        executor = CommandExecutor(
            send_command_fn=send_mock,
            get_state_fn=get_state_mock,
            state_timeout_seconds=60.0,
        )

        result = executor.execute(instruction_list, {})

        # Should not send any commands and stop
        assert send_mock.call_count == 0
        assert result.commands_executed == 0
        assert result.stop_reason == "VALIDATION_ERROR"
        assert result.error is not None

    def test_empty_command_list(self):
        """Test execution with empty instruction list."""
        instruction_list = InstructionList(commands=[], stop_reason="NO_COMMANDS", errors=[])

        send_mock = MagicMock()
        get_state_mock = MagicMock()

        executor = CommandExecutor(
            send_command_fn=send_mock,
            get_state_fn=get_state_mock,
            state_timeout_seconds=60.0,
        )

        result = executor.execute(instruction_list, {})

        # Should not send anything
        assert send_mock.call_count == 0
        assert result.commands_executed == 0
        assert result.stop_reason == "NO_COMMANDS"
        assert result.error is None


if __name__ == "__main__":
    pytest.main([__file__])

