"""Local OCR for handwritten recipe cards."""

from .logging import (
    PACKAGE_LOGGER_NAME,
    configure_logging,
    logger,
    make_log_path,
)
from .utils import (
    IMAGE_SUFFIXES,
    SQLITE_FILENAME,
    PreparedPage,
    _avoid_redundant_device_copy,
    _get_generation_model,
    _install_truncation_monitor,
    _positive_int,
    _unique_output_prefixes,
    collect_images,
    initialize_ocr_database,
    normalize_ocr_text,
    open_prepared_pages,
    save_ocr_result,
    validate_max_new_tokens,
)

__all__ = [
    "IMAGE_SUFFIXES",
    "PACKAGE_LOGGER_NAME",
    "SQLITE_FILENAME",
    "PreparedPage",
    "_avoid_redundant_device_copy",
    "_get_generation_model",
    "_install_truncation_monitor",
    "_positive_int",
    "_unique_output_prefixes",
    "collect_images",
    "configure_logging",
    "initialize_ocr_database",
    "logger",
    "make_log_path",
    "normalize_ocr_text",
    "open_prepared_pages",
    "save_ocr_result",
    "validate_max_new_tokens",
]
