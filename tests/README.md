# Test Documentation

This directory contains unit tests and integration tests for the project.

## Running Tests

### Basic Commands

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_logging_config.py

# Run specific test class
pytest tests/test_logging_config.py::TestLoggingConfig

# Run specific test method
pytest tests/test_logging_config.py::TestLoggingConfig::test_file_handler_creation
```

### Common Options

```bash
# Show verbose output
pytest -v

# Show more verbose output
pytest -vv

# Show print output (don't capture stdout/stderr)
pytest -s

# Run only failed tests
pytest --lf

# Run failed tests first, then other tests
pytest --ff

# Show test coverage
pytest --cov=logging_config --cov-report=html

# Stop at first failure
pytest -x

# Show top 10 slowest tests
pytest --durations=10
```

### Running Tests by Markers

```bash
# Run only tests marked as "slow"
pytest -m slow

# Skip tests marked as "slow"
pytest -m "not slow"
```

## Test File Structure

- `test_logging_config.py` - Tests for logging configuration module

## Test Output

When tests run, they will display:
- Test progress (`.` means passed, `F` means failed, `E` means error)
- Test result summary
- Details of failed tests

## Notes

- Tests use temporary directories (via `tmp_path` fixture) located in the system temp directory, **not in the project directory**
- All files created during tests (log files, etc.) are created in these temporary directories
- Tests automatically clean up temporary files after completion
- If tests fail, temporary directories are kept for debugging
- **No files are created in the `tests/` directory itself** - it only contains test source code
- See [pytest - tmp_path fixture](https://docs.pytest.org/en/stable/how-to/tmp_path.html) and [pytest - Temporary directories and files](https://docs.pytest.org/en/stable/reference/reference.html#tmp-path) for more information.

