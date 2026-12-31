"""Run PaddleOCR-VL on images and print the recognized blocks.

Usage:
    uv run python -m janes_pantry.run_ocr sample.jpg
    uv run janes-pantry sample.jpg path/to/card.jpg --output-dir output
    uv run janes-pantry recipes/ --output-dir output
    uv run janes-pantry path/to/card.heic --output-dir output
    uv run janes-pantry path/to/document.pdf --output-dir output
    uv run janes-pantry path/to/card.jpg --no-save
"""

import argparse
import gc
import json
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from . import (
    SQLITE_FILENAME,
    OcrBlock,
    PreparedPage,
    ProcessedPage,
    collect_images,
    configure_logging,
    encode_display_jpeg_with_size,
    logger,
    make_log_path,
    normalize_ocr_text,
    open_ocr_database,
    open_prepared_pages,
    positive_int,
    save_ocr_result_to_conn,
    scale_blocks_to_size,
    unique_output_prefixes,
    validate_max_new_tokens,
)
from .paddle_patches import (
    avoid_redundant_device_copy,
    get_generation_model,
    install_truncation_monitor,
)

DEFAULT_MAX_NEW_TOKENS = 4096


def build_ocr(device: str = "gpu:0") -> Any:
    """Build the PaddleOCR-VL pipeline (layout detection + VLM recognition)."""
    from paddleocr import PaddleOCRVL

    logger.info("Initializing PaddleOCR-VL pipeline (device=%s)", device)
    avoid_redundant_device_copy()
    install_truncation_monitor()
    ocr = PaddleOCRVL(
        device=device,
        use_queues=False,
        # Multi-column pages and tilted clippings can trigger PaddleX's
        # cross-column merge heuristic, appending one block's text to another
        # and leaving the original block empty.
        merge_layout_blocks=False,
    )
    if get_generation_model(ocr) is None:
        logger.warning(
            "Could not locate PaddleOCR-VL generation model; truncation "
            "monitoring is disabled for this pipeline"
        )
    logger.info("PaddleOCR-VL pipeline ready (device=%s)", device)
    return ocr


def _page_label(page: PreparedPage) -> str:
    if page.page_count > 1:
        return f"{page.source_path} (page {page.page_number}/{page.page_count})"
    return str(page.source_path)


def _extract_markdown(res: Any) -> str:
    """Return normalized Markdown from a PaddleOCR-VL result."""
    attr = getattr(res, "markdown", None)
    if isinstance(attr, str):
        return normalize_ocr_text(attr)
    if isinstance(attr, dict):
        text = attr.get("markdown_texts")
        if isinstance(text, str):
            return normalize_ocr_text(text)
    return ""


def extract_page_ocr(
    page: PreparedPage,
    ocr: Any,
    *,
    max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS,
) -> tuple[list[OcrBlock], str, Any]:
    """Run OCR on one prepared page and return ``(blocks, markdown, raw_result)``.

    Does not write any files or touch SQLite, making it safe and fast for
    the cloud worker and remote seeder as well as the local CLI.
    """
    max_new_tokens = validate_max_new_tokens(max_new_tokens)
    label = _page_label(page)
    model = get_generation_model(ocr)
    if model is not None:
        setattr(model, "_janes_pantry_truncated", False)  # noqa: B010

    logger.debug(
        "Running PaddleOCR-VL predict on %s (max_new_tokens=%d)",
        label,
        max_new_tokens,
    )
    started = time.perf_counter()
    results = list(ocr.predict(page.image, max_new_tokens=max_new_tokens))
    if len(results) != 1:
        raise RuntimeError(
            f"PaddleOCR-VL returned {len(results)} results for {label}; "
            "expected exactly 1"
        )
    if model is not None and getattr(model, "_janes_pantry_truncated", False):
        raise RuntimeError(
            f"OCR for {label} reached max_new_tokens={max_new_tokens} "
            "without finishing a text block, so its output would be "
            "truncated; re-run with a larger --max-new-tokens."
        )
    res = results[0]

    raw = res.json
    data = raw.get("res", raw) if isinstance(raw, dict) else raw
    raw_blocks = data.get("parsing_res_list", []) if isinstance(data, dict) else []

    blocks: list[OcrBlock] = []
    for block in raw_blocks:
        content = block.get("block_content")
        if content is None or not str(content).strip():
            continue
        bbox = block.get("block_bbox") or []
        blocks.append(
            OcrBlock(
                text=normalize_ocr_text(str(content).strip()),
                label=str(block.get("block_label") or ""),
                order=block.get("block_order"),
                box=tuple(
                    int(round(float(value)))  # noqa: RUF046 - keep explicit int coercion
                    for value in bbox
                ),
            )
        )

    markdown = _extract_markdown(res)
    logger.info(
        "Finished OCR for %s: %d text block(s) in %.2fs",
        label,
        len(blocks),
        time.perf_counter() - started,
    )
    return blocks, markdown, res


def process_source_file(
    source_path: Path, ocr: Any, max_new_tokens: int
) -> list[ProcessedPage]:
    """OCR every page of ``source_path`` into web-ready ``ProcessedPage``s."""
    pages: list[ProcessedPage] = []
    with open_prepared_pages(source_path, source_path.stem) as prepared_pages:
        for page in prepared_pages:
            blocks, markdown, _ = extract_page_ocr(
                page,
                ocr,
                max_new_tokens=max_new_tokens,
            )
            encoded_display = encode_display_jpeg_with_size(page)
            if encoded_display is not None:
                display_jpeg, source_size, display_size = encoded_display
                scaled_blocks = scale_blocks_to_size(
                    blocks, source_size, display_size
                )
            else:
                display_jpeg = None
                scaled_blocks = tuple(blocks)
            pages.append(
                ProcessedPage(
                    page_number=page.page_number,
                    page_count=page.page_count,
                    markdown=markdown,
                    blocks=scaled_blocks,
                    display_jpeg=display_jpeg,
                )
            )
    return pages


def release_vram() -> None:
    """Collect Python garbage and clear Paddle's CUDA cache when in use."""
    gc.collect()
    paddle_module = sys.modules.get("paddle")
    if paddle_module is None:
        return
    try:
        cuda = getattr(
            getattr(paddle_module, "device", None),
            "cuda",
            None,
        )
        if cuda is None:
            return
        device_count = getattr(cuda, "device_count", None)
        if callable(device_count) and device_count() <= 0:
            return
        empty_cache = getattr(cuda, "empty_cache", None)
        if callable(empty_cache):
            empty_cache()
    except Exception:  # noqa: BLE001 - best-effort cleanup should never crash caller
        logger.debug("Could not clear CUDA VRAM cache", exc_info=True)


def _atomic_write_text(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` via a sibling temp file and atomic replace."""
    fd, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def _atomic_save_result_json(res: Any, path: Path) -> None:
    """Save PaddleX result JSON via a sibling temp file and atomic replace."""
    fd, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".json"
    )
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        res.save_to_json(str(temp_path))
        os.replace(temp_path, path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def save_page_artifacts(
    page: PreparedPage,
    res: Any,
    blocks: list[OcrBlock],
    markdown: str,
    output_dir: Path,
    conn: sqlite3.Connection,
) -> None:
    """Write JSON, Markdown, and SQLite artifacts for a single OCR'd page."""
    output_dir.mkdir(parents=True, exist_ok=True)
    prefix = page.output_prefix
    lines = [block.to_dict() for block in blocks]
    input_path = (
        str(page.source_path.resolve())
        if isinstance(page.source_path, Path)
        else str(page.source_path)
    )

    json_path = output_dir / f"{prefix}_ocr.json"
    _atomic_write_text(
        json_path,
        json.dumps(
            {
                "image": str(page.source_path),
                "page": page.page_number,
                "page_count": page.page_count,
                "lines": lines,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )
    _atomic_save_result_json(res, output_dir / f"{prefix}_res.json")
    _atomic_write_text(output_dir / f"{prefix}.md", markdown)

    save_ocr_result_to_conn(
        conn,
        input_path=input_path,
        page_number=page.page_number,
        page_count=page.page_count,
        output_prefix=prefix,
        lines=blocks,
        markdown=markdown,
    )
    logger.info("Saved results for %s to %s", _page_label(page), output_dir)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run PaddleOCR-VL on images, HEIC files, PDFs, or directories "
            "(e.g. handwritten recipe cards)."
        )
    )
    parser.add_argument(
        "images",
        nargs="*",
        type=Path,
        metavar="IMAGE",
        help="Input files or directories to OCR recursively (default: sample.jpg)",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("output"),
        help=(
            "Directory for JSON/Markdown/SQLite results and the log file "
            "(default: output)"
        ),
    )
    parser.add_argument(
        "--device",
        default="gpu:0",
        help="Inference device: 'gpu:0' or 'cpu' (GPU needs paddlepaddle-gpu)",
    )
    parser.add_argument(
        "--max-new-tokens",
        type=positive_int,
        default=DEFAULT_MAX_NEW_TOKENS,
        help=(
            "Maximum generated tokens per VLM call; must be positive "
            f"(default: {DEFAULT_MAX_NEW_TOKENS}). OCR fails instead of "
            "saving output if any block hits this limit."
        ),
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Only print the recognized text; do not write output files or logs",
    )
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    return _build_parser().parse_args(argv)


def _print_result(image_ref: Path | str, blocks: list[OcrBlock]) -> None:
    print(f"\n{len(blocks)} text block(s) from {image_ref}:")
    for index, block in enumerate(blocks, start=1):
        label = block.label or "text"
        print(f"{index:2d}. [{label}] {block.text}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output_dir = None if args.no_save else args.output_dir
    log_path: Path | None = None

    if output_dir is not None:
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            log_path = make_log_path(output_dir)
        except OSError as exc:
            configure_logging()
            logger.exception(
                "Failed to prepare output directory %s: %s", output_dir, exc
            )
            return 1

    configure_logging(log_file=log_path)
    if log_path is not None:
        logger.info("Writing log to %s", log_path)

    requested = args.images or [Path("sample.jpg")]
    try:
        images = collect_images(requested)
    except (FileNotFoundError, ValueError) as exc:
        logger.error("Input validation failed: %s", exc)
        return 2

    prefixes = unique_output_prefixes(images)
    page_failures = 0
    page_successes = 0
    db_path = output_dir / SQLITE_FILENAME if output_dir is not None else None

    with ExitStack() as stack:
        conn: sqlite3.Connection | None = None
        if db_path is not None:
            try:
                conn = stack.enter_context(open_ocr_database(db_path))
            except Exception as exc:  # noqa: BLE001 - report CLI startup failures
                logger.exception(
                    "Failed to initialize SQLite database %s: %s", db_path, exc
                )
                return 1
            logger.info("Storing OCR results in %s", db_path)

        logger.info(
            "Starting OCR run: %d input(s), device=%s, max_new_tokens=%d, "
            "output_dir=%s, sqlite=%s",
            len(images),
            args.device,
            args.max_new_tokens,
            output_dir or "disabled",
            db_path or "disabled",
        )

        try:
            ocr = build_ocr(device=args.device)
        except Exception as exc:  # noqa: BLE001 - report CLI startup failures
            logger.exception("Failed to initialize OCR pipeline: %s", exc)
            return 1

        try:
            for index, (image_path, prefix) in enumerate(
                zip(images, prefixes, strict=True), start=1
            ):
                logger.info("Processing image %d/%d: %s", index, len(images), image_path)
                try:
                    with open_prepared_pages(image_path, prefix) as pages:
                        for page in pages:
                            label = _page_label(page)
                            if page.page_count > 1:
                                logger.info(
                                    "Processing page %d/%d of %s",
                                    page.page_number,
                                    page.page_count,
                                    image_path,
                                )
                            try:
                                blocks, markdown, res = extract_page_ocr(
                                    page,
                                    ocr,
                                    max_new_tokens=args.max_new_tokens,
                                )
                                if output_dir is not None and conn is not None:
                                    save_page_artifacts(
                                        page, res, blocks, markdown, output_dir, conn
                                    )
                            except Exception as exc:  # noqa: BLE001 - keep processing pages
                                page_failures += 1
                                logger.exception("Page failed (%s): %s", label, exc)
                                continue
                            page_successes += 1
                            _print_result(label, blocks)
                except Exception as exc:  # noqa: BLE001 - keep processing large batches
                    page_failures += 1
                    logger.exception(
                        "Image failed (%d/%d): %s: %s",
                        index,
                        len(images),
                        image_path,
                        exc,
                    )
        finally:
            ocr.close()

    if output_dir is not None and page_successes:
        print(f"\nSaved JSON, Markdown, and SQLite to {output_dir}/")
        if log_path is not None:
            print(f"Log file: {log_path}")
    logger.info(
        "OCR run finished: %d page(s) succeeded, %d failed",
        page_successes,
        page_failures,
    )
    if page_failures:
        logger.error("%d page(s) failed", page_failures)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
