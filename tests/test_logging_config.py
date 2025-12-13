"""
Test logging configuration module functionality

Test coverage:
1. LoggingConfig initialization (three-way output)
2. Verify stderr output (and stdout does not contain log messages)
3. Verify file handler creation and file writing
4. Verify log_queue receives messages
5. Verify log file naming format (YYYY-MM-DD-HHMMSS-bot.log)
6. Verify LoggingConfig class attributes
7. Verify fallback handling when file handler creation fails
8. Verify different log level handling
"""

import logging
import queue
import sys
from pathlib import Path
from typing import TYPE_CHECKING, List

import pytest

if TYPE_CHECKING:
    from _pytest.capture import CaptureFixture
    from _pytest.monkeypatch import MonkeyPatch

# Import module under test (from project root)
sys.path.insert(0, str(Path(__file__).parent.parent))
from logging_config import LoggingConfig


class TestLoggingConfig:
    """Test LoggingConfig class"""
    
    def test_logging_config_initialization(self, tmp_path: Path) -> None:
        """Test 1: Create LoggingConfig instance (three-way output)"""
        test_log_dir: Path = tmp_path / "test_logs"
        log_queue: queue.Queue[str] = queue.Queue()
        
        # Create logging configuration instance (will automatically execute setup)
        config: LoggingConfig = LoggingConfig(
            log_dir=test_log_dir,
            log_level=logging.DEBUG,
            log_queue=log_queue
        )
        
        # Verify configuration attributes
        assert config.log_dir == test_log_dir
        assert config.log_level == logging.DEBUG
        assert config.log_queue == log_queue
        assert config.formatter is not None
        assert isinstance(config.formatter, logging.Formatter)
    
    def test_logging_outputs_to_stderr(
        self, 
        tmp_path: Path, 
        capsys: "CaptureFixture[str]"
    ) -> None:
        """Test 2: Verify stderr has output"""
        test_log_dir: Path = tmp_path / "test_logs"
        log_queue: queue.Queue[str] = queue.Queue()
        
        config: LoggingConfig = LoggingConfig(
            log_dir=test_log_dir,
            log_level=logging.DEBUG,
            log_queue=log_queue
        )
        
        logger: logging.Logger = logging.getLogger(__name__)
        test_message: str = "Test message to stderr"
        logger.info(test_message)
        
        # Capture stdout and stderr output
        captured = capsys.readouterr()  # Returns CaptureResult object
        
        # Verify stderr has output
        assert len(captured.err) > 0, "stderr should have output"
        
        # Verify stderr contains test message
        assert test_message in captured.err, f"stderr should contain test message '{test_message}'"
        
        # Verify stdout does not contain test message (ensure logs go to stderr, not stdout)
        assert test_message not in captured.out, f"stdout should not contain test message '{test_message}', logs should go to stderr"
        
        # Verify log format (should contain timestamp and level)
        assert '[' in captured.err, "stderr should contain formatted logs (with timestamp)"
        assert 'INFO' in captured.err, "stderr should contain log level INFO"
        
        # Verify logging system is initialized (by checking if handlers exist)
        root_logger: logging.Logger = logging.getLogger()
        assert len(root_logger.handlers) > 0, "Should have at least one log handler"
    
    def test_file_handler_creation(self, tmp_path: Path) -> None:
        """Test 3: Verify file handler creation and file writing"""
        test_log_dir: Path = tmp_path / "test_logs"
        log_queue: queue.Queue[str] = queue.Queue()
        
        config: LoggingConfig = LoggingConfig(
            log_dir=test_log_dir,
            log_level=logging.DEBUG,
            log_queue=log_queue
        )
        
        # Verify log file path is generated
        log_file_path: Path | None = config.get_log_file_path()
        assert log_file_path is not None
        assert log_file_path.exists()
        
        # Verify file size is greater than 0
        assert log_file_path.stat().st_size > 0
        
        # Read file content
        with open(log_file_path, 'r', encoding='utf-8') as f:
            lines: List[str] = f.readlines()
            assert len(lines) > 0
        
        # Log some messages
        logger: logging.Logger = logging.getLogger(__name__)
        logger.debug("Test DEBUG message")
        logger.info("Test INFO message")
        logger.warning("Test WARNING message")
        logger.error("Test ERROR message")
        
        # Verify file content is updated
        with open(log_file_path, 'r', encoding='utf-8') as f:
            new_lines: List[str] = f.readlines()
            assert len(new_lines) > len(lines)
    
    def test_log_queue_receives_messages(self, tmp_path: Path) -> None:
        """Test 4: Verify log_queue has data"""
        test_log_dir: Path = tmp_path / "test_logs"
        log_queue: queue.Queue[str] = queue.Queue()
        
        config: LoggingConfig = LoggingConfig(
            log_dir=test_log_dir,
            log_level=logging.DEBUG,
            log_queue=log_queue
        )
        
        # Log some messages
        logger: logging.Logger = logging.getLogger(__name__)
        logger.debug("Queue test DEBUG message")
        logger.info("Queue test INFO message")
        logger.warning("Queue test WARNING message")
        
        # Verify queue has data
        queue_size: int = log_queue.qsize()
        assert queue_size > 0
        
        # Verify message format in queue
        log_line: str = log_queue.get_nowait()
        assert isinstance(log_line, str)
        assert len(log_line) > 0
        # Verify log format contains timestamp and level
        assert '[' in log_line  # Timestamp format
        assert ']' in log_line
    
    def test_log_file_naming_format(self, tmp_path: Path) -> None:
        """Test 5: Verify log file naming format"""
        test_log_dir: Path = tmp_path / "test_logs"
        log_queue: queue.Queue[str] = queue.Queue()
        
        config: LoggingConfig = LoggingConfig(
            log_dir=test_log_dir,
            log_level=logging.DEBUG,
            log_queue=log_queue
        )
        
        log_file_path: Path | None = config.get_log_file_path()
        assert log_file_path is not None
        
        filename: str = log_file_path.name
        
        # Verify filename format: YYYY-MM-DD-HHMMSS-bot.log
        assert filename.endswith('-bot.log'), f"Filename should end with '-bot.log', actual: {filename}"
        
        # Parse filename
        parts: List[str] = filename.split('-')
        assert len(parts) >= 4, f"Filename format incorrect, should have at least 4 parts, actual: {parts}"
        
        year: str = parts[0]
        month: str = parts[1]
        day: str = parts[2]
        time_part: str = parts[3]  # HHMMSS
        
        # Verify year is 4 digits
        assert len(year) == 4, f"Year should be 4 digits, actual: {year}"
        assert year.isdigit(), f"Year should be numeric, actual: {year}"
        
        # Verify month is 2 digits
        assert len(month) == 2, f"Month should be 2 digits, actual: {month}"
        assert month.isdigit(), f"Month should be numeric, actual: {month}"
        assert 1 <= int(month) <= 12, f"Month should be between 1-12, actual: {month}"
        
        # Verify day is 2 digits
        assert len(day) == 2, f"Day should be 2 digits, actual: {day}"
        assert day.isdigit(), f"Day should be numeric, actual: {day}"
        assert 1 <= int(day) <= 31, f"Day should be between 1-31, actual: {day}"
        
        # Verify time is 6 digits (HHMMSS)
        assert len(time_part) == 6, f"Time should be 6 digits (HHMMSS), actual: {time_part}"
        assert time_part.isdigit(), f"Time should be numeric, actual: {time_part}"
    
    def test_logging_config_attributes(self, tmp_path: Path) -> None:
        """Test 6: Verify LoggingConfig class attributes"""
        test_log_dir: Path = tmp_path / "test_logs"
        log_queue: queue.Queue[str] = queue.Queue()
        
        config: LoggingConfig = LoggingConfig(
            log_dir=test_log_dir,
            log_level=logging.INFO,  # Use different log level for testing
            log_queue=log_queue
        )
        
        # Verify all attributes exist and have correct types
        assert config.log_dir == test_log_dir
        assert config.log_level == logging.INFO
        assert config.log_queue == log_queue
        assert isinstance(config.formatter, logging.Formatter)
        # file_handler may be None (if creation failed)
        assert config.file_handler is None or isinstance(config.file_handler, logging.FileHandler)
        # log_file_path may be None (if file handler creation failed)
        assert config.log_file_path is None or isinstance(config.log_file_path, Path)
    
    def test_file_handler_fallback_on_failure(
        self, 
        tmp_path: Path, 
        monkeypatch: "MonkeyPatch"
    ) -> None:
        """Test 7: Verify fallback handling when file handler creation fails"""
        test_log_dir: Path = tmp_path / "test_logs"
        log_queue: queue.Queue[str] = queue.Queue()
        
        # Use monkeypatch to simulate mkdir failure
        import pathlib
        original_mkdir = pathlib.Path.mkdir
        
        def failing_mkdir(self: Path, *args: object, **kwargs: object) -> None:
            if self == test_log_dir:
                raise PermissionError("Permission denied")
            return original_mkdir(self, *args, **kwargs)
        
        monkeypatch.setattr(Path, "mkdir", failing_mkdir)
        
        # Create configuration (should handle file handler creation failure)
        config: LoggingConfig = LoggingConfig(
            log_dir=test_log_dir,
            log_level=logging.DEBUG,
            log_queue=log_queue
        )
        
        # Verify file handler is None (creation failed)
        assert config.file_handler is None
        assert config.log_file_path is None
        
        # Verify logging system still works (using stderr)
        logger: logging.Logger = logging.getLogger()
        assert len(logger.handlers) > 0  # Should have at least stderr handler
    
    def test_different_log_levels(self, tmp_path: Path) -> None:
        """Test 8: Verify different log level handling"""
        test_log_dir: Path = tmp_path / "test_logs"
        log_queue: queue.Queue[str] = queue.Queue()
        
        # Test INFO level
        config: LoggingConfig = LoggingConfig(
            log_dir=test_log_dir,
            log_level=logging.INFO,
            log_queue=log_queue
        )
        
        logger: logging.Logger = logging.getLogger(__name__)
        
        # DEBUG message should not be logged (because level is INFO)
        logger.debug("This DEBUG message should not appear")
        
        # INFO message should be logged
        logger.info("This INFO message should appear")
        
        # Verify queue has INFO messages
        queue_size: int = log_queue.qsize()
        # Should have at least initialization-related logs and INFO messages
        assert queue_size > 0
        
        # Clear queue for subsequent tests
        while not log_queue.empty():
            log_queue.get_nowait()
