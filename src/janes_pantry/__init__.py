"""Local OCR for handwritten recipe cards."""

from .logging import (
    PACKAGE_LOGGER_NAME,
    configure_logging,
    logger,
    make_log_path,
)
from .models import OcrBlock, PreparedPage, ProcessedPage
from .storage import (
    SQLITE_FILENAME,
    open_ocr_database,
    save_ocr_result,
    save_ocr_result_to_conn,
)
from .utils import (
    IMAGE_SUFFIXES,
    collect_images,
    encode_display_jpeg,
    encode_display_jpeg_with_size,
    normalize_ocr_text,
    open_prepared_pages,
    positive_int,
    scale_blocks_to_size,
    unique_output_prefixes,
    validate_max_new_tokens,
)

__all__ = [
    "IMAGE_SUFFIXES",
    "PACKAGE_LOGGER_NAME",
    "SQLITE_FILENAME",
    "OcrBlock",
    "PreparedPage",
    "ProcessedPage",
    "collect_images",
    "configure_logging",
    "encode_display_jpeg",
    "encode_display_jpeg_with_size",
    "logger",
    "make_log_path",
    "normalize_ocr_text",
    "open_ocr_database",
    "open_prepared_pages",
    "positive_int",
    "save_ocr_result",
    "save_ocr_result_to_conn",
    "scale_blocks_to_size",
    "unique_output_prefixes",
    "validate_max_new_tokens",
]
