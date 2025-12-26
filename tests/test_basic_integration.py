"""Basic integration test for v0.3 T4/T5.

Tests the basic flow:
1. Parse LLM output into InstructionList
2. Execute commands via CommandExecutor
3. Verify end-to-end behavior

"""

from instruction_list_parser import parse_instruction_list
from instruction_list import InstructionList
from command_executor import CommandExecutor, ExecutionResult


def test_parsing():
    """Test 1: InstructionList parsing."""
    print("=== Test 1: InstructionList Parsing ===")

    # Test 1: Valid multi-line instruction list
    print("\n1. Valid multi-line instruction list")
    llm_output = """PLAY 1 0
PLAY 2 0
END
"""
    available_commands = ["PLAY", "END"]
    result = parse_instruction_list(llm_output, available_commands)

    print(f"  is_valid: {result.is_valid}")
    print(f"  commands: {result.commands}")
    print(f"  stop_reason: {result.stop_reason}")
    print(f"  errors: {result.errors}")

    assert result.is_valid, "Should be valid"
    assert len(result.commands) == 3, "Should have 3 commands"
    assert result.commands[-1] == "END", "Last command should be END"
    assert result.stop_reason is None or "END", "Stop reason should be END or None"
    assert len(result.errors) == 0, "Should have no errors"

    print("✓ Test 1 passed\n")


def test_json_backward_compat():
    """Test 2: Old v0.2 JSON format backward compatibility."""
    print("\n2. Old v0.2 JSON format backward compatibility")

    # Test 2a: Old format should still work (parsed as single command)
    print("\n2a. Old format single command")
    llm_output = '''{"action": "PLAY 1 0", "reason": "Test reason"}'''
    available_commands = ["PLAY", "END", "WAIT"]
    result = parse_instruction_list(llm_output, available_commands)

    assert result.is_valid, "Old format should still parse as valid"
    assert len(result.commands) == 1, "Old format should parse as single command"
    assert result.commands[0] == "PLAY 1 0", "Command should be PLAY 1 0"

    print("✓ Test 2a passed\n")

    # Test 2b: Old format with invalid verb
    print("\n2b. Old format with invalid verb")
    llm_output = '''{"action": "PLAY 99 0", "reason": "Test"}'''
    available_commands = ["PLAY", "END"]
    result = parse_instruction_list(llm_output, available_commands)

    assert not result.is_valid, "Old format with invalid verb should be invalid"
    assert "invalid verb" in " ".join(result.errors).lower(), "Should have validation error"
    assert len(result.commands) == 1, "Old format should still parse as single command"

    print("✓ Test 2b passed\n")


def test_executor():
    """Test 3: CommandExecutor execution."""
    print("\n3. CommandExecutor Execution")

    # Mock send_command and get_state functions
    commands_sent = []

    def mock_send_command(command: str):
        print(f"  [EXECUTOR] Sending: {command}")
        commands_sent.append(command)

    def mock_get_state():
        # Return a simple state dict
        return {
            "game_state": {
                "combat_state": {
                    "player": {"energy": 3},
                    "hand": [
                        {"cost": 1, "name": "Card1"},
                        {"cost": 1, "name": "Card2"},
                        {"cost": 1, "name": "Card3"},
                    ],
                }
            }
        }

    executor = CommandExecutor(
        send_command_fn=mock_send_command,
        get_state_fn=mock_get_state,
        state_timeout_seconds=60.0,
    )

    # Test 3a: Execute single command
    print("\n3a. Execute single command")
    instruction_list = InstructionList(commands=["PLAY 1 0"], stop_reason=None, errors=[])

    initial_state = {
        "game_state": {
            "combat_state": {
                "player": {"energy": 3},
                "hand": [
                    {"cost": 1, "name": "Card1"},
                    {"cost": 1, "name": "Card2"},
                    {"cost": 1, "name": "Card3"},
                ]
            }
        }
    }

    result = executor.execute(instruction_list, initial_state)

    print(f"  Commands executed: {result.commands_executed}")
    print(f"  Stop reason: {result.stop_reason}")
    print(f"  Last state: {result.last_state is not None}")

    assert result.commands_executed == 1, "Should have executed 1 command"
    assert result.stop_reason == "ALL_COMMANDS_EXECUTED", "Should stop after all commands"
    assert result.error is None, "Should have no errors"
    assert len(commands_sent) == 1, f"Should have sent 1 command, got {len(commands_sent)}"
    assert "PLAY 1 0" in commands_sent, "Should have sent PLAY 1 0"

    print("✓ Test 3a passed\n")

    # Test 3b: Execute multiple commands with END
    print("\n3b. Execute multiple commands with END")
    instruction_list = InstructionList(
        commands=["PLAY 1 0", "PLAY 2 0", "END"],
        stop_reason="END",
        errors=[]
    )

    initial_state = {
        "game_state": {
            "combat_state": {
                "player": {"energy": 3},
                "hand": [
                    {"cost": 1, "name": "Card1"},
                    {"cost": 1, "name": "Card2"},
                    {"cost": 1, "name": "Card3"},
                ]
            }
        }
    }

    result = executor.execute(instruction_list, initial_state)

    print(f"  Commands executed: {result.commands_executed}")
    print(f"  Stop reason: {result.stop_reason}")
    print(f"  Last state: {result.last_state is not None}")

    assert result.commands_executed == 3, "Should have executed 3 commands"
    assert result.stop_reason == "END", "Should stop due to END"
    assert result.error is None, "Should have no errors"
    assert len(commands_sent) == 3, f"Should have sent 3 commands, got {len(commands_sent)}"
    assert "PLAY 1 0" in commands_sent, "Should have sent PLAY 1 0"
    assert "PLAY 2 0" in commands_sent, "Should have sent PLAY 2 0"
    assert "END" in commands_sent, "Should have sent END"

    print("✓ Test 3b passed\n")

    # Test 3c: Invalid instruction list (validation errors)
    print("\n3c. Invalid instruction list (validation errors)")
    instruction_list = InstructionList(
        commands=["PLAY 1 0"],
        stop_reason="VALIDATION_ERROR",
        errors=["Parse error: test"]
    )

    initial_state = {
        "game_state": {
            "combat_state": {
                "player": {"energy": 3},
            }
        }
    }

    result = executor.execute(instruction_list, initial_state)

    print(f"  Commands executed: {result.commands_executed}")
    print(f"  Stop reason: {result.stop_reason}")

    assert result.commands_executed == 0, "Should not execute any commands due to validation error"
    assert result.stop_reason == "VALIDATION_ERROR", "Should stop due to validation error"
    assert result.error is not None, "Should have error"
    assert "Parse error: test" in result.error, "Error should mention parse error"

    print("✓ Test 3c passed\n")


if __name__ == "__main__":
    print("\n" + "="*60)
    print("v0.3 T4/T5 Basic Integration Test")
    print("="*60)

    test_parsing()
    print()
    test_json_backward_compat()
    print()
    test_executor()

    print("\n" + "="*60)
    print("All basic tests completed! ✓")
    print("="*60)
