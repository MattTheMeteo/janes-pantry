"""Package-wide logging configuration for janes_pantry."""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

PACKAGE_LOGGER_NAME = "janes_pantry"
ROUTED_LOGGER_NAMES = ("paddlex", "paddle")
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

logger = logging.getLogger(PACKAGE_LOGGER_NAME)
logger.addHandler(logging.NullHandler())
_stream_handler: logging.StreamHandler | None = None
_file_handler: logging.FileHandler | None = None
_file_path: Path | None = None


def _all_managed_loggers() -> list[logging.Logger]:
    return [
        logger,
        *(logging.getLogger(name) for name in ROUTED_LOGGER_NAMES),
    ]


def make_log_path(output_dir: Path) -> Path:
    """Return a timestamped log path inside ``output_dir``."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = f"ocr_log_{timestamp}"
    candidate = output_dir / f"{base_name}.log"
    counter = 2
    while candidate.exists():
        candidate = output_dir / f"{base_name}_{counter}.log"
        counter += 1
    return candidate


def _detach_file_handler() -> None:
    global _file_handler, _file_path
    if _file_handler is None:
        return
    for managed_logger in _all_managed_loggers():
        if _file_handler in managed_logger.handlers:
            managed_logger.removeHandler(_file_handler)
    _file_handler.close()
    _file_handler = None
    _file_path = None


def configure_logging(
    level: int | str = logging.INFO,
    log_file: Path | str | None = None,
) -> logging.Logger:
    """Configure package logging and route Paddle/PaddleX logs.

    PaddleX installs its own ``paddlex`` logger handler and disables
    propagation; Paddle's loggers use names under ``paddle``. Replace PaddleX's
    handler and attach our stderr/file handlers to both namespaces so their
    output goes through the same package logging setup.
    """
    global _stream_handler, _file_handler, _file_path
    logger.setLevel(level)
    logger.propagate = False
    formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)

    if _stream_handler is None or _stream_handler not in logger.handlers:
        _stream_handler = logging.StreamHandler()
        logger.addHandler(_stream_handler)
    _stream_handler.setFormatter(formatter)
    if _stream_handler.stream is not sys.stderr:
        try:
            _stream_handler.setStream(sys.stderr)
        except ValueError:
            # The previous stream (e.g. pytest's capsys) may already be closed.
            _stream_handler.stream = sys.stderr

    if log_file is not None:
        log_path = Path(log_file).resolve()
        log_path.parent.mkdir(parents=True, exist_ok=True)
        if (
            _file_handler is None
            or _file_path != log_path
            or _file_handler not in logger.handlers
        ):
            _detach_file_handler()
            _file_handler = logging.FileHandler(log_path, encoding="utf-8")
            _file_handler.setFormatter(formatter)
            logger.addHandler(_file_handler)
            _file_path = log_path
    else:
        _detach_file_handler()

    for logger_name in ROUTED_LOGGER_NAMES:
        routed_logger = logging.getLogger(logger_name)
        for handler in list(routed_logger.handlers):
            if handler is not _stream_handler and handler is not _file_handler:
                routed_logger.removeHandler(handler)
        if _stream_handler not in routed_logger.handlers:
            routed_logger.addHandler(_stream_handler)
        if _file_handler is not None and _file_handler not in routed_logger.handlers:
            routed_logger.addHandler(_file_handler)
        routed_logger.setLevel(level)
        routed_logger.propagate = False

    return logger
