"""Data models for OCR pages, blocks, and processed results."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class PreparedPage:
    """One OCR-ready page from an image, HEIC file, or PDF."""

    source_path: Path
    page_number: int
    page_count: int
    image: str | np.ndarray
    output_prefix: str


@dataclass(frozen=True)
class OcrBlock:
    """One recognized text block from PaddleOCR-VL."""

    text: str
    label: str = ""
    order: int | None = None
    box: tuple[int, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "label": self.label,
            "order": self.order,
            "box": list(self.box),
        }


@dataclass(frozen=True)
class ProcessedPage:
    """OCR output for a single page, ready for the web API or remote seeding."""

    page_number: int
    page_count: int
    markdown: str
    blocks: tuple[OcrBlock, ...]
    display_jpeg: bytes | None = None
    title: str | None = None
