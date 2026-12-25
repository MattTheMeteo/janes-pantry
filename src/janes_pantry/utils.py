"""Utility helpers for janes_pantry."""

import argparse
import io
import re
from collections.abc import Generator, Iterable, Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path

import numpy as np

from .logging import logger
from .models import PreparedPage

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


@cache
def _register_heif_opener() -> None:
    import pillow_heif

    pillow_heif.register_heif_opener()


def _load_heif_as_bgr(image_path: Path) -> np.ndarray:
    _register_heif_opener()
    from PIL import Image, ImageOps

    with Image.open(image_path) as image:
        rgb = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
    return np.ascontiguousarray(rgb[:, :, ::-1])


def encode_display_jpeg(
    page: PreparedPage, *, max_dimension: int = 1800, quality: int = 84
) -> bytes | None:
    """Encode a browser-friendly JPEG for HEIC/PDF pages (or return None for web images).

    Browsers such as Chrome and Firefox cannot display raw HEIC or PDF files in
    ``<img>`` elements, so we render a clean JPEG copy from the already-decoded
    page array.
    """
    if not isinstance(page.image, np.ndarray):
        return None
    from PIL import Image

    rgb = page.image[:, :, ::-1]
    pil_image = Image.fromarray(rgb, mode="RGB")
    if max(pil_image.size) > max_dimension:
        pil_image.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    pil_image.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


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


def validate_max_new_tokens(value: int) -> int:
    """Return ``value`` if it is a valid positive token limit."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"max_new_tokens must be a positive integer, got {value!r}")
    return value


def positive_int(value: str) -> int:
    """Argparse type validator for positive integers."""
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


def unique_output_prefixes(images: Iterable[Path]) -> list[str]:
    """Generate case-insensitive unique filename stems for a batch of inputs."""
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
