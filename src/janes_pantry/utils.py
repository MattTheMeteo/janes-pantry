"""Utility helpers for janes_pantry."""

import argparse
import io
import re
from collections.abc import Generator, Iterable, Iterator, Sequence
from contextlib import contextmanager
from functools import cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, ImageSequence

from .logging import logger
from .models import OcrBlock, PreparedPage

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
MULTIPAGE_SUFFIXES = {".pdf", ".tif", ".tiff"}
UNSAFE_DISPLAY_SUFFIXES = {
    ".bmp",
    ".heic",
    ".heif",
    ".pdf",
    ".tif",
    ".tiff",
}

_DEGREE_TOKEN = r"(?:\{\s*(?:d|o|\\circ|\\degree)\s*\}|(?:d|o|\\circ|\\degree))"
_FRACTION_MATH_RE = re.compile(
    r"\$\s*(\d+)?\s*\\frac\s*\{\s*(\d+)\s*\}\s*\{\s*(\d+)\s*\}\s*\$"
)
_DEGREE_MATH_RE = re.compile(
    rf"\$\s*(\d+(?:\.\d+)?)\s*\^\s*{_DEGREE_TOKEN}(?:\s*([A-Za-z]))?\s*\$"
)
_DEGREE_PLAIN_RE = re.compile(rf"(\d+(?:\.\d+)?)\s*\^\s*{_DEGREE_TOKEN}")


def normalize_ocr_text(text: str) -> str:
    """Clean harmless VLM math formatting such as fractions and degree signs."""

    def fraction_replacement(match: re.Match[str]) -> str:
        whole, numerator, denominator = match.groups()
        value = f"{numerator}/{denominator}"
        return f"{whole} {value}" if whole else value

    def degree_math_replacement(match: re.Match[str]) -> str:
        degrees, unit = match.groups()
        return f"{degrees}°" + (f" {unit}" if unit else "")

    text = _FRACTION_MATH_RE.sub(fraction_replacement, text)
    text = _DEGREE_MATH_RE.sub(degree_math_replacement, text)
    text = _DEGREE_PLAIN_RE.sub(lambda match: f"{match.group(1)}°", text)
    return text


@cache
def _register_heif_opener() -> None:
    import pillow_heif

    pillow_heif.register_heif_opener()


def _image_to_bgr(image: Image.Image) -> np.ndarray:
    """Convert a decoded PIL image to BGR, compositing transparency onto white."""
    if image.mode == "P" and "transparency" in image.info:
        image = image.convert("RGBA")
    if image.mode in {"RGBA", "LA", "PA"}:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        rgb = np.asarray(background)
    else:
        rgb = np.asarray(image.convert("RGB"))
    return np.ascontiguousarray(rgb[:, :, ::-1])


def encode_display_jpeg_with_size(
    page: PreparedPage,
    *,
    max_dimension: int = 1800,
    quality: int = 84,
    always: bool = False,
) -> tuple[bytes, tuple[int, int], tuple[int, int]] | None:
    """Encode a browser-friendly JPEG and return ``(bytes, source_size, display_size)``.

    Browsers such as Chrome and Firefox cannot display raw HEIC, PDF, TIFF, or
    BMP files in ``<img>`` elements, so we render a clean JPEG copy from the
    already-decoded page array. Pass ``always=True`` to also produce an
    EXIF-stripped JPEG for otherwise browser-safe raster formats.
    """
    if (
        not always
        and page.source_path.suffix.lower() not in UNSAFE_DISPLAY_SUFFIXES
    ):
        return None
    if not isinstance(page.image, np.ndarray):
        return None

    rgb = np.ascontiguousarray(page.image[:, :, ::-1])
    pil_image = Image.fromarray(rgb)
    source_size = pil_image.size
    if max(source_size) > max_dimension:
        pil_image.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
    display_size = pil_image.size
    buffer = io.BytesIO()
    pil_image.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue(), source_size, display_size


def encode_display_jpeg(
    page: PreparedPage,
    *,
    max_dimension: int = 1800,
    quality: int = 84,
    always: bool = False,
) -> bytes | None:
    """Encode a browser-friendly JPEG for HEIC/PDF/TIFF/BMP pages."""
    encoded = encode_display_jpeg_with_size(
        page,
        max_dimension=max_dimension,
        quality=quality,
        always=always,
    )
    return encoded[0] if encoded is not None else None


def scale_blocks_to_size(
    blocks: Sequence[OcrBlock],
    source_size: tuple[int, int],
    target_size: tuple[int, int],
) -> tuple[OcrBlock, ...]:
    """Scale 4-coordinate block boxes from ``source_size`` to ``target_size``."""
    src_w, src_h = source_size
    dst_w, dst_h = target_size
    if (src_w, src_h) == (dst_w, dst_h) or src_w <= 0 or src_h <= 0:
        return tuple(blocks)
    scale_x = dst_w / src_w
    scale_y = dst_h / src_h
    scaled: list[OcrBlock] = []
    for block in blocks:
        if len(block.box) == 4:
            x1, y1, x2, y2 = block.box
            scaled.append(
                OcrBlock(
                    text=block.text,
                    label=block.label,
                    order=block.order,
                    box=(
                        int(round(x1 * scale_x)),  # noqa: RUF046 - explicit int coercion
                        int(round(y1 * scale_y)),  # noqa: RUF046 - explicit int coercion
                        int(round(x2 * scale_x)),  # noqa: RUF046 - explicit int coercion
                        int(round(y2 * scale_y)),  # noqa: RUF046 - explicit int coercion
                    ),
                )
            )
        else:
            scaled.append(block)
    return tuple(scaled)


@contextmanager
def open_prepared_pages(
    image_path: Path,
    base_prefix: str,
    *,
    max_pdf_pages: int = 50,
    max_pdf_edge: int = 3000,
) -> Generator[Iterator[PreparedPage]]:
    """Yield a page iterator for a raster image, HEIC file, or PDF.

    All raster images are decoded through Pillow so ``Image.MAX_IMAGE_PIXELS``
    protects against decompression bombs and EXIF orientation is applied
    uniformly. Multi-frame TIFFs yield one page per frame. PDFs are rendered
    page by page through pypdfium2, capped by page count and longest edge, and
    closed when the context exits.
    """
    suffix = image_path.suffix.lower()
    if suffix in PDF_SUFFIXES:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(str(image_path))
        try:
            page_count = len(pdf)
            if page_count == 0:
                raise ValueError(f"PDF contains no pages: {image_path}")
            if page_count > max_pdf_pages:
                raise ValueError(
                    f"PDF has {page_count} pages, exceeding the limit of "
                    f"{max_pdf_pages}: {image_path}"
                )

            def pages() -> Iterator[PreparedPage]:
                for index in range(page_count):
                    page = pdf[index]
                    try:
                        width, height = page.get_size()
                        longest_edge = max(width, height)
                        scale = (
                            min(2.0, max_pdf_edge / longest_edge)
                            if longest_edge > 0
                            else 2.0
                        )
                        bitmap = page.render(scale=scale)
                        try:
                            pil_image = bitmap.to_pil().convert("RGB")
                        finally:
                            bitmap.close()
                    finally:
                        page.close()
                    if max(pil_image.size) > max_pdf_edge:
                        pil_image.thumbnail(
                            (max_pdf_edge, max_pdf_edge), Image.Resampling.LANCZOS
                        )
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
    else:
        yield _iter_raster_pages(image_path, base_prefix)


def _iter_raster_pages(image_path: Path, base_prefix: str) -> Iterator[PreparedPage]:
    suffix = image_path.suffix.lower()
    if suffix in HEIF_SUFFIXES:
        _register_heif_opener()

    with Image.open(image_path) as image:
        if suffix in {".tif", ".tiff"}:
            page_count = max(1, int(getattr(image, "n_frames", 1)))
            for page_number, frame in enumerate(
                ImageSequence.Iterator(image), start=1
            ):
                oriented = ImageOps.exif_transpose(frame.copy())
                bgr = _image_to_bgr(oriented)
                prefix = (
                    base_prefix
                    if page_count == 1
                    else f"{base_prefix}_page_{page_number}"
                )
                yield PreparedPage(
                    source_path=image_path,
                    page_number=page_number,
                    page_count=page_count,
                    image=bgr,
                    output_prefix=prefix,
                )
            return

        oriented = ImageOps.exif_transpose(image.copy())
        yield PreparedPage(
            source_path=image_path,
            page_number=1,
            page_count=1,
            image=_image_to_bgr(oriented),
            output_prefix=base_prefix,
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


def _matches_page_namespace(value: str, namespace: str) -> bool:
    if not value.startswith(namespace):
        return False
    return value[len(namespace) :].isdigit()


def _prefix_conflicts(
    candidate: str, used: set[str], reserved_namespaces: set[str]
) -> bool:
    lower = candidate.lower()
    if lower in used:
        return True
    if any(
        _matches_page_namespace(lower, namespace)
        for namespace in reserved_namespaces
    ):
        return True
    page_namespace = f"{lower}_page_"
    return any(_matches_page_namespace(key, page_namespace) for key in used)


def unique_output_prefixes(images: Iterable[Path]) -> list[str]:
    """Generate case-insensitive unique filename stems for a batch of inputs.

    Multi-page documents derive output prefixes like ``stem_page_N``, so their
    namespace is reserved to prevent collisions with inputs such as
    ``stem_page_1.jpg``.
    """
    used: set[str] = set()
    reserved_namespaces: set[str] = set()
    prefixes: list[str] = []
    for image_path in images:
        stem = image_path.stem
        candidate = stem
        counter = 2
        while _prefix_conflicts(candidate, used, reserved_namespaces):
            candidate = f"{stem}_{counter}"
            counter += 1
        lower = candidate.lower()
        used.add(lower)
        if image_path.suffix.lower() in MULTIPAGE_SUFFIXES:
            reserved_namespaces.add(f"{lower}_page_")
        prefixes.append(candidate)
    return prefixes
