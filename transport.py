"""
Transport layer module for CommunicationMod protocol

Implements stdin/stdout protocol communication:
1. Send 'ready' signal to stdout
2. Send commands to stdout
3. Read and parse JSON state from stdin in a background thread
"""

import json
import logging
import queue
import sys
import threading
from typing import Dict, Any, Optional


logger = logging.getLogger(__name__)

_trace_recorder: Any | None = None


def set_trace_recorder(recorder: Any | None) -> None:
    """Set a process-wide trace recorder used by send_command().

    We keep protocol writes explicit and small: send_ready/send_command remain the only
    stdout write points. Tracing is best-effort and must never break protocol.
    """
    global _trace_recorder
    _trace_recorder = recorder


# Design note:
# - We intentionally keep protocol writes as small, explicit functions (send_ready/send_command)
#   so that stdout (the protocol channel) has only two easy-to-audit write points.
# - If/when we need easier dependency injection (stdin/stdout), lifecycle management, or richer
#   behaviors (metrics, validation, throttling), we can refactor into a `Transport` class that
#   owns stdin/stdout and manages a `StdinReaderThread` instance.
def send_ready() -> None:
    """
    Send 'ready' signal to stdout (with newline and flush)

    This function should be called once at startup to signal that
    the client is ready to receive state updates.

    Note: This function writes directly to stdout, which is the protocol channel.
    Do not use print() or logging to stdout in this module.
    """
    try:
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        logger.debug("Sent 'ready' signal to stdout")
    except (IOError, OSError) as e:
        logger.error(f"Failed to send 'ready' signal: {e}", exc_info=True)
        raise


def send_command(command: str) -> None:
    """
    Send command to stdout (with newline and flush)

    Args:
        command: Command string to send (e.g., "START", "PLAY 0", etc.)

    Note: This function writes directly to stdout, which is the protocol channel.
    Do not use print() or logging to stdout in this module.
    """
    if not isinstance(command, str):
        raise TypeError(f"Command must be a string, got {type(command)}")

    if not command:
        logger.warning("Attempted to send empty command")
        return

    try:
        sys.stdout.write(f"{command}\n")
        sys.stdout.flush()
        logger.debug(f"Sent command to stdout: {command}")
        # Trace after successful write+flush only (step_id should reflect actually sent commands).
        try:
            tr = _trace_recorder
            if tr is not None:
                tr.record_command_sent(command=command)
        except Exception:
            pass
    except (IOError, OSError) as e:
        logger.error(f"Failed to send command '{command}': {e}", exc_info=True)
        raise


class StdinReaderThread(threading.Thread):
    """
    Background thread that reads JSON state from stdin and parses it

    This thread continuously reads lines from stdin, parses them as JSON,
    and puts the parsed state dict into the state_queue. The queue is
    cleared before adding new state to ensure only the latest state is kept.

    Attributes:
        _state_queue: Queue for storing parsed state dicts (internal)
        _running: Internal flag to control thread execution (set to False to stop)
    """

    def __init__(self, state_queue: queue.Queue) -> None:
        """
        Initialize StdinReaderThread

        Args:
            state_queue: Queue for storing parsed state dicts (queue.Queue)
        """
        super().__init__(daemon=True, name="StdinReaderThread")
        self._state_queue: queue.Queue = state_queue
        self._running: bool = True

        logger.debug("StdinReaderThread initialized")

    @property
    def running(self) -> bool:
        """
        Read-only running flag. (setter is not implemented)

        Exposed for observability/tests without allowing external mutation.
        Use stop() to request shutdown.
        """
        return self._running

    def run(self) -> None:
        """
        Main thread loop: read from stdin, parse JSON, and put into queue

        This method runs in a loop until:
        - EOF is encountered (readline() returns empty string)
        - running flag is set to False
        - An unexpected error occurs

        JSON parsing failures are logged but do not stop the thread.
        """
        # NOTE (Windows stability):
        # We've seen rare Windows "fatal exception: 0x80000003" crashes in pytest runs
        # originating from logging calls inside this background thread while the logging
        # subsystem is being torn down. To minimize risk, keep thread lifecycle logs at DEBUG
        # and avoid logging in `finally` (which can run during interpreter shutdown).
        logger.debug("StdinReaderThread started")

        try:
            while self._running:
                try:
                    # Read line from stdin
                    line: Optional[str] = sys.stdin.readline()

                    # Check for EOF (readline() returns empty string on EOF)
                    if not line:
                        logger.debug("EOF encountered on stdin, stopping reader thread")
                        break

                    # Strip whitespace (including newline)
                    line = line.strip()

                    # Skip empty lines
                    if not line:
                        logger.debug("Received empty line from stdin, skipping")
                        continue

                    # Parse JSON
                    try:
                        state: Dict[str, Any] = json.loads(line)

                        # Validate that parsed result is a dict
                        if not isinstance(state, dict):
                            logger.warning(
                                f"Parsed JSON is not a dict, got {type(state)}, skipping"
                            )
                            continue

                        # Clear queue before adding new state (keep only latest)
                        self._clear_queue()

                        # Put new state into queue
                        self._state_queue.put_nowait(state)
                        logger.debug("Successfully parsed and queued state")

                    except json.JSONDecodeError as e:
                        # JSON parsing failed, log error but continue
                        logger.warning(
                            f"Failed to parse JSON from stdin: {e}. "
                            f"Line content (first 100 chars): {line[:100]}"
                        )
                        continue

                except Exception as e:
                    # Unexpected error in read loop, log but continue
                    logger.error(
                        f"Unexpected error in stdin read loop: {e}", exc_info=True
                    )
                    # Continue loop instead of breaking to keep thread alive
                    continue

        except Exception as e:
            # Fatal error that breaks the loop
            logger.error(f"Fatal error in StdinReaderThread: {e}", exc_info=True)
        finally:
            # Avoid logging here; see note at top of run().
            pass

    def _clear_queue(self) -> None:
        """
        Clear all items from state_queue (keep only latest state)

        This method removes all existing items from the queue to ensure
        only the latest state is kept, preventing queue buildup.
        """
        try:
            while not self._state_queue.empty():
                self._state_queue.get_nowait()
        except queue.Empty:
            # Queue is already empty, nothing to do
            pass
        except Exception as e:
            # Unexpected error when clearing queue
            logger.warning(f"Error while clearing queue: {e}", exc_info=True)

    def stop(self) -> None:
        """
        Signal the thread to stop

        Note: This sets the running flag to False, but the thread may
        continue until it finishes reading the current line. To force
        immediate stop, you may need to close stdin or terminate the process.
        """
        logger.debug("Stop signal received for StdinReaderThread")
        self._running = False
