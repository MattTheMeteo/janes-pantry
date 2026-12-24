"""Run PaddleOCR-VL on images and print the recognized blocks.

Usage:
    uv run python -m janes_pantry.run_ocr sample.jpg
    uv run janes-pantry sample.jpg path/to/card.jpg --output-dir output
    uv run janes-pantry recipes/ --output-dir output
    uv run janes-pantry path/to/card.heic --output-dir output
    uv run janes-pantry path/to/document.pdf --output-dir output
    uv run janes-pantry path/to/card.jpg --no-save
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from paddleocr import PaddleOCRVL

from . import (
    IMAGE_SUFFIXES,
    SQLITE_FILENAME,
    PreparedPage,
    _avoid_redundant_device_copy,
    _get_generation_model,
    _install_truncation_monitor,
    _positive_int,
    _unique_output_prefixes,
    collect_images,
    configure_logging,
    initialize_ocr_database,
    logger,
    make_log_path,
    normalize_ocr_text,
    open_prepared_pages,
    save_ocr_result,
    validate_max_new_tokens,
)

_DEFAULT_MAX_NEW_TOKENS = 4096


def build_ocr(device: str = "gpu:0") -> PaddleOCRVL:
    """Build the PaddleOCR-VL pipeline (layout detection + VLM recognition)."""
    logger.info("Initializing PaddleOCR-VL pipeline (device=%s)", device)
    _avoid_redundant_device_copy()
    _install_truncation_monitor()
    ocr = PaddleOCRVL(
        device=device,
        use_queues=False,
        # Multi-column pages and tilted clippings can trigger PaddleX's
        # cross-column merge heuristic, appending one block's text to another
        # and leaving the original block empty.
        merge_layout_blocks=False,
    )
    logger.info("PaddleOCR-VL pipeline ready (device=%s)", device)
    return ocr


def _validate_input_path(image_path: Path) -> None:
    if not image_path.is_file():
        raise FileNotFoundError(f"Input file not found: {image_path}")
    if image_path.suffix.lower() not in IMAGE_SUFFIXES:
        raise ValueError(
            f"Unsupported input type {image_path.suffix!r} for {image_path}; "
            f"expected one of {sorted(IMAGE_SUFFIXES)}"
        )


def _page_label(page: PreparedPage) -> str:
    if page.page_count > 1:
        return f"{page.source_path} (page {page.page_number}/{page.page_count})"
    return str(page.source_path)


def _ocr_prepared_page(
    page: PreparedPage,
    ocr: PaddleOCRVL,
    output_dir: Path | None = None,
    max_new_tokens: int = _DEFAULT_MAX_NEW_TOKENS,
) -> list[dict[str, object]]:
    label = _page_label(page)
    model = _get_generation_model(ocr)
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
    blocks = data.get("parsing_res_list", []) if isinstance(data, dict) else []

    lines: list[dict[str, object]] = []
    for block in blocks:
        content = block.get("block_content")
        if content is None or not str(content).strip():
            continue
        bbox = block.get("block_bbox") or []
        lines.append(
            {
                "text": normalize_ocr_text(str(content).strip()),
                "label": str(block.get("block_label") or ""),
                "order": block.get("block_order"),
                "box": [int(value) for value in bbox],
            }
        )

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        prefix = page.output_prefix
        # Normalized text-block JSON (similar to the old _ocr.json output).
        json_path = output_dir / f"{prefix}_ocr.json"
        json_path.write_text(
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
            encoding="utf-8",
        )
        # Full PaddleOCR-VL result (<prefix>_res.json) and Markdown (<prefix>.md).
        res.save_to_json(str(output_dir / f"{prefix}_res.json"))
        markdown_path = output_dir / f"{prefix}.md"
        res.save_to_markdown(str(markdown_path))
        raw_markdown = markdown_path.read_text(encoding="utf-8")
        markdown = normalize_ocr_text(raw_markdown)
        if markdown != raw_markdown:
            markdown_path.write_text(markdown, encoding="utf-8")
        save_ocr_result(
            output_dir / SQLITE_FILENAME,
            input_path=str(page.source_path),
            page_number=page.page_number,
            page_count=page.page_count,
            output_prefix=prefix,
            lines=lines,
            markdown=markdown,
        )
        logger.info("Saved results for %s to %s", label, output_dir)

    logger.info(
        "Finished OCR for %s: %d text block(s) in %.2fs",
        label,
        len(lines),
        time.perf_counter() - started,
    )
    return lines


def ocr_image(
    image_path: Path,
    ocr: PaddleOCRVL,
    output_dir: Path | None = None,
    max_new_tokens: int = _DEFAULT_MAX_NEW_TOKENS,
    output_prefix: str | None = None,
) -> list[dict[str, object]]:
    """Run OCR on one image/HEIC/PDF and return text blocks.

    Multi-page PDFs are processed page by page and their lines are returned
    concatenated in page order.
    """
    max_new_tokens = validate_max_new_tokens(max_new_tokens)
    _validate_input_path(image_path)
    base_prefix = output_prefix or image_path.stem

    all_lines: list[dict[str, object]] = []
    with open_prepared_pages(image_path, base_prefix) as pages:
        for page in pages:
            lines = _ocr_prepared_page(
                page,
                ocr,
                output_dir=output_dir,
                max_new_tokens=max_new_tokens,
            )
            if page.page_count > 1:
                for line in lines:
                    line["page"] = page.page_number
            all_lines.extend(lines)
    return all_lines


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
        help=("Input files or directories to OCR recursively (default: sample.jpg)"),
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
        type=_positive_int,
        default=_DEFAULT_MAX_NEW_TOKENS,
        help=(
            "Maximum generated tokens per VLM call; must be positive "
            f"(default: {_DEFAULT_MAX_NEW_TOKENS}). OCR fails instead of "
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


def _print_result(image_ref: Path | str, lines: list[dict[str, object]]) -> None:
    print(f"\n{len(lines)} text block(s) from {image_ref}:")
    for index, line in enumerate(lines, start=1):
        label = line["label"] or "text"
        print(f"{index:2d}. [{label}] {line['text']}")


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

    db_path = None
    if output_dir is not None:
        db_path = output_dir / SQLITE_FILENAME
        try:
            initialize_ocr_database(db_path)
        except Exception as exc:  # noqa: BLE001 - report CLI startup failures
            logger.exception(
                "Failed to initialize SQLite database %s: %s", db_path, exc
            )
            return 1
        logger.info("Storing OCR results in %s", db_path)

    prefixes = _unique_output_prefixes(images)
    page_failures = 0
    page_successes = 0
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
                            lines = _ocr_prepared_page(
                                page,
                                ocr,
                                output_dir=output_dir,
                                max_new_tokens=args.max_new_tokens,
                            )
                        except Exception as exc:  # noqa: BLE001 - keep processing pages
                            page_failures += 1
                            logger.exception("Page failed (%s): %s", label, exc)
                            continue
                        page_successes += 1
                        _print_result(label, lines)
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
