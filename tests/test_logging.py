"""Tests for the package logger configuration."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from janes_pantry.logging import (
    PACKAGE_LOGGER_NAME,
    configure_logging,
    logger,
    make_log_path,
)


def test_configure_logging_is_idempotent_and_writes_to_stderr(capsys) -> None:
    assert logger.name == PACKAGE_LOGGER_NAME

    configured = configure_logging(logging.DEBUG)
    assert configured is logger
    assert logger.level == logging.DEBUG
    assert logger.propagate is False

    handler_count = len(logger.handlers)
    configure_logging(logging.INFO)
    assert logger.level == logging.INFO
    assert len(logger.handlers) == handler_count

    logger.info("logging-test-message")
    captured = capsys.readouterr()
    assert "INFO janes_pantry: logging-test-message" in captured.err


def test_configure_logging_writes_timestamped_log_file(tmp_path: Path) -> None:
    log_path = make_log_path(tmp_path)
    assert tmp_path == log_path.parent
    assert re.fullmatch(r"ocr_log_\d{8}_\d{6}(?:_\d+)?\.log", log_path.name)

    configure_logging(logging.INFO, log_file=log_path)
    logger.info("file-log-message")

    text = log_path.read_text(encoding="utf-8")
    assert "INFO janes_pantry: file-log-message" in text
    configure_logging(logging.INFO)


def test_configure_logging_routes_paddle_logs(tmp_path: Path, capsys) -> None:
    log_path = make_log_path(tmp_path)
    paddlex_logger = logging.getLogger("paddlex")
    paddle_logger = logging.getLogger("paddle")
    # Simulate PaddleX's own pre-existing handler that should be replaced.
    existing_handler = logging.StreamHandler()
    paddlex_logger.addHandler(existing_handler)
    paddlex_logger.propagate = False

    configure_logging(logging.INFO, log_file=log_path)
    assert existing_handler not in paddlex_logger.handlers
    assert paddlex_logger.propagate is False
    assert paddle_logger.propagate is False

    paddlex_logger.info("paddlex-route-test")
    paddle_logger.warning("paddle-route-test")
    captured = capsys.readouterr()
    text = log_path.read_text(encoding="utf-8")

    assert captured.err.count("paddlex-route-test") == 1
    assert captured.err.count("paddle-route-test") == 1
    assert "INFO paddlex: paddlex-route-test" in captured.err
    assert "WARNING paddle: paddle-route-test" in captured.err
    assert text.count("paddlex-route-test") == 1
    assert text.count("paddle-route-test") == 1
    configure_logging(logging.INFO)
