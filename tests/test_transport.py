"""
Test transport module functionality

Test coverage:
1. send_ready() outputs 'ready\n' to stdout
2. send_command() outputs command with newline to stdout
3. StdinReaderThread reads and parses JSON from stdin
4. StdinReaderThread handles JSON parsing failures gracefully
5. StdinReaderThread handles EOF correctly
6. StdinReaderThread clears queue before adding new state (keep only latest)
7. StdinReaderThread skips empty lines
8. StdinReaderThread validates parsed JSON is a dict
9. send_command() handles empty command
10. send_command() handles non-string command
11. StdinReaderThread is a daemon thread
12. StdinReaderThread stop() method sets running flag
13. StdinReaderThread handles multiple valid states rapidly
"""

import io
import json
import logging
import queue
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from _pytest.capture import CaptureFixture
    from _pytest.monkeypatch import MonkeyPatch

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))
from transport import StdinReaderThread, send_command, send_ready


class TestSendReady:
    """Test send_ready() function"""

    def test_send_ready_outputs_to_stdout(self, capsys: "CaptureFixture[str]") -> None:
        """Test 1: send_ready() outputs 'ready\n' to stdout"""
        # Configure logging to avoid stderr noise
        logging.basicConfig(level=logging.WARNING)

        # Call send_ready()
        send_ready()

        # Capture stdout and stderr
        captured = capsys.readouterr()

        # Verify stdout contains 'ready\n'
        assert (
            captured.out == "ready\n"
        ), f"Expected stdout to be 'ready\\n', got: {repr(captured.out)}"

        # Verify stderr does not contain 'ready' (protocol should not pollute stderr)
        assert (
            "ready" not in captured.err
        ), "stderr should not contain 'ready' (protocol output should go to stdout only)"


class TestSendCommand:
    """Test send_command() function"""

    def test_send_command_outputs_to_stdout(
        self, capsys: "CaptureFixture[str]"
    ) -> None:
        """Test 2: send_command() outputs command with newline to stdout"""
        logging.basicConfig(level=logging.WARNING)

        # Test various commands
        test_commands = [
            "START",
            "PLAY 0",
            "CHOOSE 1",
            "END",
            "WAIT",
        ]

        for cmd in test_commands:
            send_command(cmd)
            captured = capsys.readouterr()
            assert (
                captured.out == f"{cmd}\n"
            ), f"Expected stdout to be '{cmd}\\n', got: {repr(captured.out)}"

    def test_send_command_handles_empty_command(
        self, capsys: "CaptureFixture[str]"
    ) -> None:
        """Test 3: send_command() handles empty command"""
        logging.basicConfig(level=logging.WARNING)

        # Empty command should be handled gracefully (warning logged, no output)
        send_command("")

        captured = capsys.readouterr()
        # Empty command should not produce stdout output
        assert captured.out == ""

    def test_send_command_handles_non_string_command(self) -> None:
        """Test 4: send_command() raises TypeError for non-string command"""
        logging.basicConfig(level=logging.WARNING)

        # Non-string command should raise TypeError
        with pytest.raises(TypeError, match="Command must be a string"):
            send_command(123)  # type: ignore

        with pytest.raises(TypeError, match="Command must be a string"):
            send_command(None)  # type: ignore

        with pytest.raises(TypeError, match="Command must be a string"):
            send_command(["START"])  # type: ignore


class TestStdinReaderThread:
    """Test StdinReaderThread class"""

    def test_stdin_reader_reads_and_parses_json(self) -> None:
        """Test 5: StdinReaderThread reads and parses JSON from stdin"""
        # Create queue for state
        state_queue: queue.Queue = queue.Queue()

        # Create test JSON state
        test_state = {
            "ready_for_command": True,
            "in_game": True,
            "screen_type": "combat",
            "available_commands": ["PLAY", "END"],
        }
        test_json = json.dumps(test_state)

        # Create StringIO to simulate stdin
        stdin_mock = io.StringIO(test_json + "\n")

        # Monkey patch sys.stdin
        original_stdin = sys.stdin
        sys.stdin = stdin_mock  # type: ignore

        try:
            # Create and start thread
            reader = StdinReaderThread(state_queue)
            reader.start()

            # Wait for thread to process (with timeout)
            time.sleep(0.1)

            # Stop thread
            reader.stop()
            reader.join(timeout=1.0)

            # Verify state was queued
            assert not state_queue.empty(), "State queue should not be empty"

            # Get state from queue
            queued_state = state_queue.get_nowait()

            # Verify state matches
            assert (
                queued_state == test_state
            ), f"Expected state {test_state}, got {queued_state}"
        finally:
            # Restore original stdin
            sys.stdin = original_stdin

    def test_stdin_reader_handles_json_parsing_failure(self) -> None:
        """Test 6: StdinReaderThread handles JSON parsing failures gracefully"""
        state_queue: queue.Queue = queue.Queue()

        # Create invalid JSON
        invalid_json = '{"invalid": json}'  # Missing quotes around 'json'

        stdin_mock = io.StringIO(invalid_json + "\n")
        original_stdin = sys.stdin
        sys.stdin = stdin_mock  # type: ignore

        try:
            reader = StdinReaderThread(state_queue)
            reader.start()

            # Wait for thread to process
            time.sleep(0.1)

            reader.stop()
            reader.join(timeout=1.0)

            # Verify queue is empty (invalid JSON should not be queued)
            assert (
                state_queue.empty()
            ), "State queue should be empty after JSON parsing failure"
        finally:
            sys.stdin = original_stdin

    def test_stdin_reader_handles_eof(self) -> None:
        """Test 7: StdinReaderThread handles EOF correctly"""
        state_queue: queue.Queue = queue.Queue()

        # Create empty StringIO (simulates EOF immediately)
        stdin_mock = io.StringIO("")
        original_stdin = sys.stdin
        sys.stdin = stdin_mock  # type: ignore

        try:
            reader = StdinReaderThread(state_queue)
            reader.start()

            # Wait for thread to detect EOF and stop
            reader.join(timeout=1.0)

            # Verify thread has stopped
            assert not reader.is_alive(), "Thread should have stopped after EOF"

            # Verify queue is empty
            assert state_queue.empty(), "State queue should be empty after EOF"
        finally:
            sys.stdin = original_stdin

    def test_stdin_reader_clears_queue_before_adding_new_state(self) -> None:
        """Test 8: StdinReaderThread clears queue before adding new state"""
        state_queue: queue.Queue = queue.Queue()

        # Create multiple JSON states
        state1 = {"state": 1, "value": "first"}
        state2 = {"state": 2, "value": "second"}
        state3 = {"state": 3, "value": "third"}

        # Create stdin with multiple states (rapidly sent)
        stdin_content = (
            "\n".join(
                [
                    json.dumps(state1),
                    json.dumps(state2),
                    json.dumps(state3),
                ]
            )
            + "\n"
        )

        stdin_mock = io.StringIO(stdin_content)
        original_stdin = sys.stdin
        sys.stdin = stdin_mock  # type: ignore

        try:
            reader = StdinReaderThread(state_queue)
            reader.start()

            # Wait for all states to be processed
            time.sleep(0.2)

            reader.stop()
            reader.join(timeout=1.0)

            # Verify only the latest state is in queue
            assert (
                state_queue.qsize() == 1
            ), f"Queue should contain only 1 state (latest), got {state_queue.qsize()}"

            # Verify it's the latest state
            latest_state = state_queue.get_nowait()
            assert (
                latest_state == state3
            ), f"Expected latest state {state3}, got {latest_state}"
        finally:
            sys.stdin = original_stdin

    def test_stdin_reader_skips_empty_lines(self) -> None:
        """Test 9: StdinReaderThread skips empty lines"""
        state_queue: queue.Queue = queue.Queue()

        # Create stdin with empty lines and valid JSON
        test_state = {"test": "value"}
        stdin_content = "\n\n" + json.dumps(test_state) + "\n\n"

        stdin_mock = io.StringIO(stdin_content)
        original_stdin = sys.stdin
        sys.stdin = stdin_mock  # type: ignore

        try:
            reader = StdinReaderThread(state_queue)
            reader.start()

            # Wait for thread to process
            time.sleep(0.1)

            reader.stop()
            reader.join(timeout=1.0)

            # Verify only one state was queued (empty lines skipped)
            assert state_queue.qsize() == 1, (
                f"Queue should contain only 1 state (empty lines skipped), "
                f"got {state_queue.qsize()}"
            )

            queued_state = state_queue.get_nowait()
            assert queued_state == test_state
        finally:
            sys.stdin = original_stdin

    def test_stdin_reader_validates_parsed_json_is_dict(self) -> None:
        """Test 10: StdinReaderThread validates parsed JSON is a dict"""
        state_queue: queue.Queue = queue.Queue()

        # Create JSON that is not a dict (e.g., array or string)
        test_cases = [
            '["array", "value"]',  # Array
            '"just a string"',  # String
            "123",  # Number
            "true",  # Boolean
        ]

        for test_json in test_cases:
            stdin_mock = io.StringIO(test_json + "\n")
            original_stdin = sys.stdin
            sys.stdin = stdin_mock  # type: ignore

            try:
                reader = StdinReaderThread(state_queue)
                reader.start()

                # Wait for thread to process
                time.sleep(0.1)

                reader.stop()
                reader.join(timeout=1.0)

                # Verify queue is empty (non-dict JSON should not be queued)
                assert (
                    state_queue.empty()
                ), f"Queue should be empty after non-dict JSON: {test_json}"
            finally:
                sys.stdin = original_stdin

    def test_stdin_reader_is_daemon_thread(self) -> None:
        """Test 11: StdinReaderThread is a daemon thread"""
        state_queue: queue.Queue = queue.Queue()

        reader = StdinReaderThread(state_queue)

        # Verify thread is daemon
        assert reader.daemon is True, "StdinReaderThread should be a daemon thread"

    def test_stdin_reader_stop_method(self) -> None:
        """Test 12: StdinReaderThread stop() method sets running flag"""
        state_queue: queue.Queue = queue.Queue()

        reader = StdinReaderThread(state_queue)

        # Verify running flag is initially True
        assert reader.running is True

        # Call stop()
        reader.stop()

        # Verify running flag is False
        assert reader.running is False

    def test_stdin_reader_handles_multiple_valid_states_rapidly(self) -> None:
        """Test 13: StdinReaderThread handles multiple valid states rapidly"""
        state_queue: queue.Queue = queue.Queue()

        # Create many states
        states = [{"index": i} for i in range(10)]
        stdin_content = "\n".join(json.dumps(s) for s in states) + "\n"

        stdin_mock = io.StringIO(stdin_content)
        original_stdin = sys.stdin
        sys.stdin = stdin_mock  # type: ignore

        try:
            reader = StdinReaderThread(state_queue)
            reader.start()

            # Wait for all states to be processed
            time.sleep(0.2)

            reader.stop()
            reader.join(timeout=1.0)

            # Verify only the latest state is in queue
            assert (
                state_queue.qsize() == 1
            ), f"Queue should contain only 1 state (latest), got {state_queue.qsize()}"

            # Verify it's the last state
            latest_state = state_queue.get_nowait()
            assert (
                latest_state == states[-1]
            ), f"Expected latest state {states[-1]}, got {latest_state}"
        finally:
            sys.stdin = original_stdin
