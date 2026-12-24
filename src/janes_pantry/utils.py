"""Utility helpers for janes_pantry."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections.abc import Generator, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import paddle
import paddlex.inference.models.doc_vlm.predictor as doc_vlm_predictor
from paddlex.inference.models.doc_vlm.modeling.paddleocr_vl._paddleocr_vl import (
    PaddleOCRVLForConditionalGeneration,
)

from .logging import logger

IMAGE_SUFFIXES = {
    ".bmp",
    ".heic",
    ".heif",
    ".jpeg",
    ".jpg",
    ".pdf",
    ".png",
    ".tif",
    ".tiff",
    ".webp",
}
HEIF_SUFFIXES = {".heic", ".heif"}
PDF_SUFFIXES = {".pdf"}
SQLITE_FILENAME = "ocr_results.db"

_no_redundant_copy_installed = False
_truncation_monitor_installed = False
_heif_opener_registered = False

_FRACTION_MATH_RE = re.compile(
    r"\$\s*(\d+)?\s*\\frac\s*\{\s*(\d+)\s*\}\s*\{\s*(\d+)\s*\}\s*\$"
)
_DEGREE_MATH_RE = re.compile(
    r"\$\s*(\d+(?:\.\d+)?)\s*\^\s*\{\s*(?:d|o|\\circ|\\degree)\s*\}\s*\$"
)
_DEGREE_PLAIN_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*\^\s*\{\s*(?:d|o|\\circ|\\degree)\s*\}"
)


def normalize_ocr_text(text: str) -> str:
    """Clean harmless VLM math formatting such as fractions and degree signs."""

    def fraction_replacement(match: re.Match[str]) -> str:
        whole, numerator, denominator = match.groups()
        value = f"{numerator}/{denominator}"
        return f"{whole} {value}" if whole else value

    text = _FRACTION_MATH_RE.sub(fraction_replacement, text)
    text = _DEGREE_MATH_RE.sub(lambda match: f"{match.group(1)}°", text)
    text = _DEGREE_PLAIN_RE.sub(lambda match: f"{match.group(1)}°", text)
    return text


@dataclass(frozen=True)
class PreparedPage:
    """One OCR-ready page from an image, HEIC file, or PDF."""

    source_path: Path
    page_number: int
    page_count: int
    image: str | np.ndarray
    output_prefix: str


def _ensure_heif_opener() -> None:
    global _heif_opener_registered
    if _heif_opener_registered:
        return
    import pillow_heif

    pillow_heif.register_heif_opener()
    _heif_opener_registered = True


def _load_heif_as_bgr(image_path: Path) -> np.ndarray:
    _ensure_heif_opener()
    from PIL import Image, ImageOps

    with Image.open(image_path) as image:
        rgb = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
    return np.ascontiguousarray(rgb[:, :, ::-1])


@contextmanager
def open_prepared_pages(
    image_path: Path, base_prefix: str
) -> Generator[Iterator[PreparedPage]]:
    """Yield a page iterator for a normal image, HEIC, or PDF.

    Normal images and HEIC files yield one page. PDFs are rendered page by
    page through pypdfium2 and closed when the context exits.
    """
    suffix = image_path.suffix.lower()
    if suffix in PDF_SUFFIXES:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(str(image_path))
        try:
            page_count = len(pdf)
            if page_count == 0:
                raise ValueError(f"PDF contains no pages: {image_path}")

            def pages() -> Iterator[PreparedPage]:
                for index in range(page_count):
                    page = pdf[index]
                    try:
                        bitmap = page.render(scale=2.0)
                        try:
                            pil_image = bitmap.to_pil().convert("RGB")
                        finally:
                            bitmap.close()
                    finally:
                        page.close()
                    rgb = np.asarray(pil_image)
                    bgr = np.ascontiguousarray(rgb[:, :, ::-1])
                    prefix = (
                        base_prefix
                        if page_count == 1
                        else f"{base_prefix}_page_{index + 1}"
                    )
                    yield PreparedPage(
                        source_path=image_path,
                        page_number=index + 1,
                        page_count=page_count,
                        image=bgr,
                        output_prefix=prefix,
                    )

            yield pages()
        finally:
            pdf.close()
    elif suffix in HEIF_SUFFIXES:
        yield iter(
            [
                PreparedPage(
                    source_path=image_path,
                    page_number=1,
                    page_count=1,
                    image=_load_heif_as_bgr(image_path),
                    output_prefix=base_prefix,
                )
            ]
        )
    else:
        yield iter(
            [
                PreparedPage(
                    source_path=image_path,
                    page_number=1,
                    page_count=1,
                    image=str(image_path),
                    output_prefix=base_prefix,
                )
            ]
        )


def _avoid_redundant_device_copy() -> None:
    """Skip PaddleX's redundant same-device copy of preprocessed tensors.

    ``DocVLMLocalPredictor.process()`` replaces its preprocessed ``data`` dict
    with the result of ``_switch_inputs_to_device(data)``. The stock helper
    calls ``paddle.to_tensor(tensor, place=device)`` even when the tensor is
    already on that device, which allocates a new tensor and queues an async
    GPU-to-GPU copy before the source tensors are dropped. With Paddle 3.4.0's
    stream-safe CUDA allocator that can deadlock the first embedding kernel.

    Keep already-on-device tensors in place, and synchronize only if an actual
    cross-device copy is needed. Verified with paddlepaddle-gpu 3.4.0; re-test
    when upgrading Paddle or PaddleX.
    """
    global _no_redundant_copy_installed
    if _no_redundant_copy_installed:
        return
    predictor_cls = doc_vlm_predictor.DocVLMLocalPredictor

    def _switch_inputs_to_device(self, input_dict):
        if self.device is None:
            return input_dict
        target = paddle.device._convert_to_place(self.device)
        moved = {}
        copied = False
        for key, value in input_dict.items():
            if not isinstance(value, paddle.Tensor) or value.place == target:
                moved[key] = value
            else:
                moved[key] = paddle.to_tensor(value, place=self.device)
                copied = True
        if copied:
            paddle.device.synchronize(self.device)
        return moved

    predictor_cls._switch_inputs_to_device = _switch_inputs_to_device
    _no_redundant_copy_installed = True


def _install_truncation_monitor() -> None:
    """Flag generations that hit ``max_new_tokens`` without emitting EOS.

    PaddleOCR-VL's predictor discards the generated token IDs after decoding,
    so truncation is otherwise invisible in the returned text. The wrapper
    leaves generation behavior unchanged and only records a flag on the model
    instance when any sequence finishes without an EOS token.
    """
    global _truncation_monitor_installed
    if _truncation_monitor_installed:
        return
    model_cls = PaddleOCRVLForConditionalGeneration

    original_generate = model_cls.generate

    def generate(self, inputs, **kwargs):
        result = original_generate(self, inputs, **kwargs)
        if kwargs.get("max_new_tokens") is None:
            return result

        ids = result[0] if isinstance(result, tuple) else result
        eos_token_id = getattr(self.config, "eos_token_id", None)
        if eos_token_id is None:
            eos_token_id = getattr(self.generation_config, "eos_token_id", None)
        if eos_token_id is None:
            return result

        eos_ids = (
            set(eos_token_id)
            if isinstance(eos_token_id, (list, tuple, set))
            else {eos_token_id}
        )
        rows = ids.tolist()
        if rows and not isinstance(rows[0], list):
            rows = [rows]
        if any(not eos_ids.intersection(row) for row in rows):
            setattr(self, "_janes_pantry_truncated", True)  # noqa: B010
        return result

    model_cls.generate = generate
    _truncation_monitor_installed = True


def _get_generation_model(
    ocr: object,
) -> PaddleOCRVLForConditionalGeneration | None:
    pipeline = getattr(ocr, "paddlex_pipeline", None)
    predictor = getattr(pipeline, "vl_rec_model", None)
    model = getattr(predictor, "infer", None)
    return model if isinstance(model, PaddleOCRVLForConditionalGeneration) else None


def validate_max_new_tokens(value: int) -> int:
    """Return ``value`` if it is a valid positive token limit."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"max_new_tokens must be a positive integer, got {value!r}")
    return value


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid int value: {value!r}") from exc
    try:
        return validate_max_new_tokens(parsed)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def collect_images(inputs: Iterable[Path]) -> list[Path]:
    """Expand input files and directories into a deduplicated ordered list."""
    collected: list[Path] = []
    seen: set[Path] = set()
    for raw_path in inputs:
        path = Path(raw_path)
        if path.is_dir():
            logger.info("Scanning directory for supported files: %s", path)
            candidates = sorted(
                candidate
                for candidate in path.rglob("*")
                if candidate.is_file() and candidate.suffix.lower() in IMAGE_SUFFIXES
            )
            logger.info("Found %d supported file(s) in %s", len(candidates), path)
        elif path.is_file():
            if path.suffix.lower() not in IMAGE_SUFFIXES:
                raise ValueError(
                    f"Unsupported input type {path.suffix!r} for {path}; "
                    f"expected one of {sorted(IMAGE_SUFFIXES)}"
                )
            candidates = [path]
        else:
            raise FileNotFoundError(f"Input file or directory not found: {path}")

        for candidate in candidates:
            key = candidate.resolve()
            if key not in seen:
                seen.add(key)
                collected.append(candidate)
            else:
                logger.debug("Skipping duplicate input file: %s", candidate)

    if not collected:
        raise ValueError("No supported files found in the given paths")
    return collected


def _unique_output_prefixes(images: Iterable[Path]) -> list[str]:
    used: set[str] = set()
    prefixes: list[str] = []
    for image_path in images:
        stem = image_path.stem
        candidate = stem
        counter = 2
        while candidate.lower() in used:
            candidate = f"{stem}_{counter}"
            counter += 1
        used.add(candidate.lower())
        prefixes.append(candidate)
    return prefixes


_DATABASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS ocr_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    input_path TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    output_prefix TEXT NOT NULL,
    text TEXT NOT NULL,
    markdown TEXT NOT NULL,
    lines_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (input_path, page_number)
);
CREATE TABLE IF NOT EXISTS ocr_blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL REFERENCES ocr_pages(id) ON DELETE CASCADE,
    block_index INTEGER NOT NULL,
    label TEXT NOT NULL,
    block_order INTEGER,
    bbox_json TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ocr_blocks_page_id ON ocr_blocks(page_id);
"""


def _create_database_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_DATABASE_SCHEMA)


def initialize_ocr_database(db_path: Path) -> None:
    """Create the OCR results database and schema if needed."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        _create_database_schema(conn)


def save_ocr_result(
    db_path: Path,
    *,
    input_path: str,
    page_number: int,
    page_count: int,
    output_prefix: str,
    lines: list[dict[str, object]],
    markdown: str,
) -> None:
    """Insert or update one page's OCR result and its text blocks."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(str(line.get("text", "")) for line in lines)
    lines_json = json.dumps(lines, ensure_ascii=False)
    created_at = datetime.now(UTC).isoformat(timespec="seconds")

    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        _create_database_schema(conn)
        conn.execute(
            """
            INSERT INTO ocr_pages (
                input_path, page_number, page_count, output_prefix,
                text, markdown, lines_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(input_path, page_number) DO UPDATE SET
                page_count = excluded.page_count,
                output_prefix = excluded.output_prefix,
                text = excluded.text,
                markdown = excluded.markdown,
                lines_json = excluded.lines_json,
                created_at = excluded.created_at
            """,
            (
                input_path,
                page_number,
                page_count,
                output_prefix,
                text,
                markdown,
                lines_json,
                created_at,
            ),
        )
        row = conn.execute(
            "SELECT id FROM ocr_pages WHERE input_path = ? AND page_number = ?",
            (input_path, page_number),
        ).fetchone()
        assert row is not None
        page_id = int(row[0])
        conn.execute("DELETE FROM ocr_blocks WHERE page_id = ?", (page_id,))
        conn.executemany(
            """
            INSERT INTO ocr_blocks (
                page_id, block_index, label, block_order, bbox_json, text
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    page_id,
                    block_index,
                    str(line.get("label") or ""),
                    line.get("order"),
                    json.dumps(line.get("box", []), ensure_ascii=False),
                    str(line.get("text", "")),
                )
                for block_index, line in enumerate(lines)
            ],
        )
