"""
Logging configuration module

Implements three-way logging output:
1. stderr: Standard error stream output
2. File: Time-named log files
3. GUI queue: Custom QueueHandler that writes log lines to a queue for GUI display

Log file naming format: YYYY-MM-DD-HHMMSS-bot.log
Log directory: typically `llm_slay_the_spire_log/` under the project root (see `config.BOT_LOG_DIR`).
"""

import logging
import logging.handlers
import queue
from datetime import datetime
from pathlib import Path
from typing import Optional


class QueueHandler(logging.Handler):
    """
    Custom log Handler that writes formatted log lines to a queue (for GUI display)

    Thread-safe: queue.Queue is thread-safe, multiple threads can safely write to the queue
    """

    # Truncate very long log lines for GUI rendering. File/stderr handlers keep full logs.
    _MAX_GUI_LOG_CHARS = 4000

    def __init__(self, log_queue: queue.Queue):
        """
        Initialize QueueHandler

        Args:
            log_queue: Queue for storing log lines (queue.Queue)
        """
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        """
        Format log record as string and write to queue

        Args:
            record: Log record object
        """
        try:
            # Format log record as string
            formatted_message = self.format(record)

            # Avoid flooding the GUI with huge log lines (e.g., full state JSON).
            if (
                isinstance(formatted_message, str)
                and self._MAX_GUI_LOG_CHARS > 0
                and len(formatted_message) > self._MAX_GUI_LOG_CHARS
            ):
                formatted_message = (
                    formatted_message[: self._MAX_GUI_LOG_CHARS] + "...<truncated>"
                )

            # Write formatted log line to queue (non-blocking)
            self.log_queue.put_nowait(formatted_message)
        except Exception:
            # If writing to queue fails, ignore exception (avoid crash due to logging system error)
            # Note: Cannot use logging.exception() here, as it may cause recursion
            pass


class LoggingConfig:
    """
    Logging configuration class

    Responsible for configuring and managing three-way logging output (stderr, file, GUI queue)
    """

    def __init__(
        self,
        log_dir: Path,
        log_level: int = logging.DEBUG,
        log_queue: Optional[queue.Queue] = None,
    ):
        """
        Initialize logging configuration

        Args:
            log_dir: Log directory path (typically `llm_slay_the_spire_log/` under project root)
            log_level: Log level (default: logging.DEBUG)
            log_queue: Log queue for GUI display (optional, if None then GUI handler is not created)
        """
        self.log_dir = log_dir
        self.log_level = log_level
        self.log_queue = log_queue
        self.formatter = self._create_formatter()
        self.file_handler: Optional[logging.FileHandler] = None
        self.log_file_path: Optional[Path] = None

        # Execute logging configuration
        self.setup()

    def _create_formatter(self) -> logging.Formatter:
        """
        Create log formatter

        Format: [timestamp] [level] message

        Returns:
            Formatter object
        """
        return logging.Formatter(
            fmt="[%(asctime)s] [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        )

    def _get_log_file_path(self) -> Path:
        """
        Generate log file path (time-named)

        Format: YYYY-MM-DD-HHMMSS-bot.log
        Example: 2025-12-13-143022-bot.log

        Returns:
            Full path to log file
        """
        timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
        filename = f"{timestamp}-bot.log"
        return self.log_dir / filename

    def _create_file_handler(self) -> Optional[logging.FileHandler]:
        """
        Create file log handler

        If log directory creation fails, returns None (fallback to stderr only)

        Returns:
            FileHandler object, or None if creation fails
        """
        try:
            # Create log directory (if it doesn't exist)
            self.log_dir.mkdir(parents=True, exist_ok=True)

            # Generate log file path
            self.log_file_path = self._get_log_file_path()

            # Create FileHandler
            file_handler = logging.FileHandler(
                self.log_file_path, mode="a", encoding="utf-8"  # Append mode
            )

            return file_handler

        except (OSError, PermissionError) as e:
            # Log directory creation failed (permission issues, disk full, etc.)
            # Log warning to stderr (logging may not be fully configured yet, use print to stderr)
            import sys

            print(f"Warning: Failed to create log file handler: {e}", file=sys.stderr)
            return None

    def _create_gui_handler(self) -> QueueHandler:
        """
        Create GUI log handler (custom QueueHandler)

        Returns:
            QueueHandler object
        """
        if self.log_queue is None:
            raise ValueError("log_queue is required to create GUI handler")
        return QueueHandler(self.log_queue)

    def setup(self) -> None:
        """
        Configure logging system, set up three-way output (stderr, file, GUI queue)

        If file handler creation fails, fallback to stderr and GUI queue only (if provided)
        """
        # Get root logger
        root_logger = logging.getLogger()

        # Clear existing handlers (avoid duplicate configuration)
        root_logger.handlers.clear()

        # Set log level
        root_logger.setLevel(self.log_level)

        # 1. Create stderr handler (always created, as fallback)
        stderr_handler = logging.StreamHandler()
        stderr_handler.setLevel(self.log_level)
        stderr_handler.setFormatter(self.formatter)
        root_logger.addHandler(stderr_handler)

        # 2. Create file handler (may fail, need fallback handling)
        self.file_handler = self._create_file_handler()
        if self.file_handler is not None:
            self.file_handler.setLevel(self.log_level)
            self.file_handler.setFormatter(self.formatter)
            root_logger.addHandler(self.file_handler)
            # Log successful file handler creation
            root_logger.info(f"File log handler created: {self.log_file_path}")
        else:
            # File handler creation failed, log warning (using stderr handler)
            root_logger.warning(
                "File log handler creation failed, falling back to stderr only"
            )

        # 3. Create GUI handler (if log_queue is provided)
        if self.log_queue is not None:
            gui_handler = self._create_gui_handler()
            gui_handler.setLevel(self.log_level)
            gui_handler.setFormatter(self.formatter)
            root_logger.addHandler(gui_handler)
            root_logger.debug("GUI log handler created")

        # Log logging system initialization completion
        root_logger.info("Logging system initialized")

    def get_log_file_path(self) -> Optional[Path]:
        """
        Get current log file path

        Returns:
            Log file path, or None if file handler creation failed
        """
        return self.log_file_path


def setup_logging(
    *,
    log_dir: Path,
    log_level: int = logging.DEBUG,
    log_queue: Optional[queue.Queue] = None,
) -> LoggingConfig:
    """Configure the root logger and return the configuration object.

    This small wrapper exists to align with the iteration v0.1 design doc wording
    (`logging_config.setup_logging()`), while keeping the underlying implementation
    in `LoggingConfig`.
    """

    return LoggingConfig(log_dir=log_dir, log_level=log_level, log_queue=log_queue)
