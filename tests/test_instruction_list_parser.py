"""Unit tests for InstructionListParser (v0.3 T4)."""

import pytest

from instruction_list_parser import parse_instruction_list
from instruction_list import InstructionList


class TestInstructionListParser:
    """Test cases for instruction list parsing."""

    def test_valid_instruction_list(self):
        """Test parsing a valid multi-line instruction list."""
        llm_output = """PLAY 1 0
PLAY 2 0
END
"""
        available_commands = ["PLAY", "END", "POTION", "WAIT"]

        result = parse_instruction_list(llm_output, available_commands)

        assert result.is_valid, "Valid instruction list should be valid"
        assert len(result.commands) == 3, "Should have 3 commands"
        assert result.commands[0] == "PLAY 1 0"
        assert result.commands[1] == "PLAY 2 0"
        assert result.commands[2] == "END"
        assert result.stop_reason is None or len(result.errors) == 0

    def test_json_format_single_command(self):
        """Test parsing old v0.2 JSON format (single action)."""
        llm_output = '''{"action": "PLAY 1 0", "reason": "Test reason"}'''
        available_commands = ["PLAY", "END", "WAIT"]

        result = parse_instruction_list(llm_output, available_commands)

        # For backward compatibility, old format should parse as single command
        assert result.is_valid, "Old JSON format should be valid"
        assert len(result.commands) == 1, "Should parse as single command"
        assert result.commands[0] == "PLAY 1 0", "Command should be PLAY 1 0"

    def test_json_format_multiple_commands(self):
        """Test parsing JSON with multiple commands (should fail)."""
        llm_output = '''{"action": ["PLAY 1 0", "PLAY 2 0"], "reason": "Test"}'''
        available_commands = ["PLAY", "END"]

        # Parser should reject multiple commands in old format
        assert not result.is_valid, "Multiple commands in old format should be invalid"
        assert "multiple commands" in " ".join(result.errors).lower()

    def test_markdown_code_blocks(self):
        """Test parsing markdown code blocks."""
        llm_output = """```json
{"action": "PLAY 1 0", "reason": "Test"}
```
"""
        available_commands = ["PLAY", "END"]

        result = parse_instruction_list(llm_output, available_commands)

        assert result.is_valid, "Markdown code blocks should be stripped and parsed"
        assert len(result.commands) == 1
        assert result.commands[0] == "PLAY 1 0"

    def test_end_must_be_alone(self):
        """Test that END command must be alone on its line."""
        llm_output = "PLAY 1 0 END"
        available_commands = ["PLAY", "END"]

        result = parse_instruction_list(llm_output, available_commands)

        # END is alone, so should be valid
        assert result.is_valid, "END alone should be valid"
        assert "END not alone" not in " ".join(result.errors).lower()
        assert result.commands[0] == "PLAY 1 0"
        assert result.commands[1] == "END"

    def test_end_not_alone(self):
        """Test that END command NOT alone is invalid."""
        test_cases = [
            "PLAY 1 0 END extra",  # END with extra text
            "PLAY 1 0\nPLAY 2 0\nEND",  # END on new line (valid)
            "END PLAY 1 0",  # END with command before (invalid)
        ]

        for llm_output in test_cases:
            available_commands = ["PLAY", "END"]

            result = parse_instruction_list(llm_output, available_commands)

            assert not result.is_valid, "END not alone should be invalid"
            assert "END not alone" in " ".join(result.errors).lower()

    def test_invalid_verb(self):
        """Test that invalid verbs are rejected."""
        llm_output = "PLAY 99 0"  # Invalid verb
        available_commands = ["PLAY", "END", "WAIT"]

        result = parse_instruction_list(llm_output, available_commands)

        assert not result.is_valid, "Invalid verb should cause validation error"
        assert "invalid verb" in " ".join(result.errors).lower()
        assert "PLAY 99" in " ".join(result.errors).lower()

    def test_empty_output(self):
        """Test empty LLM output."""
        llm_output = ""
        available_commands = ["PLAY", "END"]

        result = parse_instruction_list(llm_output, available_commands)

        assert not result.is_valid, "Empty output should be invalid"
        assert "empty output" in " ".join(result.errors).lower()
        assert len(result.commands) == 0

    def test_mixed_explanations(self):
        """Test that mixed explanations are handled."""
        llm_output = """Play card 1
Play card 2
Wait for next state
"""
        available_commands = ["PLAY", "WAIT"]

        result = parse_instruction_list(llm_output, available_commands)

        # Should extract only commands, ignoring explanations
        assert result.is_valid, "Mixed explanations should still parse commands"
        assert len(result.commands) == 2
        assert result.commands[0] == "PLAY card 1"
        assert result.commands[1] == "WAIT for next state"


if __name__ == "__main__":
    pytest.main([__file__])

