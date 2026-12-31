"""Fast unit tests for OCR normalization, PDF/HEIC loading, truncation, and CLI."""

import io
import json
import sqlite3
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pillow_heif
import pytest
from PIL import Image

from janes_pantry import paddle_patches, run_ocr, storage, utils
from janes_pantry.models import OcrBlock, PreparedPage

pillow_heif.register_heif_opener()


class FakeResult:
    def __init__(
        self, blocks: list[dict[str, object]], markdown: str = "# fake\n"
    ) -> None:
        self.json = {"res": {"parsing_res_list": blocks}}
        self.markdown = markdown
        self.saved: dict[str, str] = {}

    def save_to_json(self, path: str) -> None:
        self.saved["json"] = path
        Path(path).write_text('{"fake": true}\n', encoding="utf-8")


class FakeOCR:
    def __init__(self, results: list[FakeResult]) -> None:
        self.results = results
        self.calls: list[tuple[Any, dict[str, Any]]] = []

    def predict(self, image: Any, **kwargs: Any) -> list[FakeResult]:
        self.calls.append((image, kwargs))
        return self.results


class FakePipeline:
    def __init__(self) -> None:
        self.closed = False
        self.calls: list[tuple[Any, dict[str, Any]]] = []

    def predict(self, image: Any, **kwargs: Any) -> list[FakeResult]:
        self.calls.append((image, kwargs))
        page_number = len(self.calls)
        return [
            FakeResult(
                [
                    {
                        "block_content": f"text {page_number}",
                        "block_label": "text",
                        "block_order": 1,
                        "block_bbox": [0, 0, 10, 10],
                    }
                ],
                markdown=f"# page {page_number}\n",
            )
        ]

    def close(self) -> None:
        self.closed = True


def _make_image(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"fake image")
    return path


def _make_heic(path: Path) -> Path:
    Image.new("RGB", (80, 60), (255, 0, 0)).save(path, format="HEIF")
    return path


def _make_pdf(path: Path, page_count: int = 2) -> Path:
    images = [Image.new("RGB", (120, 80), (255, 255, 255)) for _ in range(page_count)]
    images[0].save(path, "PDF", save_all=True, append_images=images[1:])
    return path


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Mix - Bake  $ 350^{d} $ - 45 mins", "Mix - Bake  350° - 45 mins"),
        ("Bake 350^{\\circ} until golden", "Bake 350° until golden"),
        ("one $ 10\\frac{1}{4} $-ounce can", "one 10 1/4-ounce can"),
        ("$ \\frac{2}{3} $ cup instant potato flakes", "2/3 cup instant potato flakes"),
        ("$ 1\\frac{1}{2} $ cups minced mushrooms", "1 1/2 cups minced mushrooms"),
        ("Bake at $ 350^\\circ $ until golden", "Bake at 350° until golden"),
        ("Bake at $ 350^\\circ F $ until golden", "Bake at 350° F until golden"),
        ("Bake at 350^\\circ F until golden", "Bake at 350° F until golden"),
        ("Heat $ 180^d $", "Heat 180°"),
    ],
)
def test_normalize_ocr_text(raw: str, expected: str) -> None:
    assert utils.normalize_ocr_text(raw) == expected


def test_collect_images_expands_directory_recursively_and_dedupes(
    tmp_path: Path,
) -> None:
    card = _make_image(tmp_path / "recipes" / "card.jpg")
    nested = _make_image(tmp_path / "recipes" / "nested" / "scan.PNG")
    heic = _make_image(tmp_path / "recipes" / "phone.heic")
    pdf = _make_image(tmp_path / "recipes" / "scanned.pdf")
    (tmp_path / "recipes" / "notes.txt").write_text("not an image", encoding="utf-8")

    images = utils.collect_images([tmp_path / "recipes", card])
    assert images == [card, nested, heic, pdf]


def test_collect_images_rejects_unsupported_and_missing_paths(
    tmp_path: Path,
) -> None:
    text_file = tmp_path / "notes.txt"
    text_file.write_text("not an image", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported input type"):
        utils.collect_images([text_file])

    with pytest.raises(FileNotFoundError, match="not found"):
        utils.collect_images([tmp_path / "missing.jpg"])

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with pytest.raises(ValueError, match="No supported files"):
        utils.collect_images([empty_dir])


def test_unique_output_prefixes_handles_collisions() -> None:
    images = [
        Path("a/card.jpg"),
        Path("b/card.jpg"),
        Path("c/card_2.jpg"),
        Path("d/cover.png"),
    ]
    prefixes = utils.unique_output_prefixes(images)
    assert prefixes == ["card", "card_2", "card_2_2", "cover"]
    assert len(set(prefixes)) == len(prefixes)


def test_unique_output_prefixes_avoids_pdf_page_collisions() -> None:
    assert utils.unique_output_prefixes(
        [Path("doc.pdf"), Path("doc_page_1.jpg")]
    ) == ["doc", "doc_page_1_2"]
    assert utils.unique_output_prefixes(
        [Path("doc_page_1.jpg"), Path("doc.pdf")]
    ) == ["doc_page_1", "doc_2"]


def test_extract_page_ocr_filters_empty_blocks_and_normalizes(tmp_path: Path) -> None:
    image = _make_image(tmp_path / "card.jpg")
    page = PreparedPage(image, 1, 1, str(image), "card")
    result = FakeResult(
        [
            {
                "block_content": "  Bake at $ 350^{d} $  ",
                "block_label": "text",
                "block_order": 1,
                "block_bbox": [1, 2, 3, 4],
            },
            {"block_content": "   ", "block_label": "text", "block_order": 2},
            {"block_content": None, "block_label": "text", "block_order": 3},
        ],
        markdown="# Bake at $ 350^{d} $\n",
    )

    blocks, markdown, _ = run_ocr.extract_page_ocr(page, FakeOCR([result]), max_new_tokens=77)

    assert blocks == [OcrBlock(text="Bake at 350°", label="text", order=1, box=(1, 2, 3, 4))]
    assert markdown == "# Bake at 350°\n"


def test_extract_page_ocr_rounds_float_bbox(tmp_path: Path) -> None:
    image = _make_image(tmp_path / "card.jpg")
    page = PreparedPage(image, 1, 1, str(image), "card")
    result = FakeResult(
        [
            {
                "block_content": "ok",
                "block_label": "text",
                "block_bbox": [1.2, 2.6, 3.4, 4.7],
            }
        ]
    )

    blocks, _, _ = run_ocr.extract_page_ocr(page, FakeOCR([result]))

    assert blocks[0].box == (1, 3, 3, 5)


def test_open_prepared_pages_handles_heic_and_multipage_pdf(tmp_path: Path) -> None:
    heic = _make_heic(tmp_path / "card.heic")
    with utils.open_prepared_pages(heic, "card") as pages:
        heic_pages = list(pages)
    assert len(heic_pages) == 1
    assert isinstance(heic_pages[0].image, np.ndarray)
    assert heic_pages[0].image.shape == (60, 80, 3)

    pdf = _make_pdf(tmp_path / "doc.pdf", page_count=2)
    with utils.open_prepared_pages(pdf, "doc") as pages:
        pdf_pages = list(pages)
    assert [(p.page_number, p.page_count, p.output_prefix) for p in pdf_pages] == [
        (1, 2, "doc_page_1"),
        (2, 2, "doc_page_2"),
    ]


def test_open_prepared_pages_handles_multipage_tiff(tmp_path: Path) -> None:
    tiff = tmp_path / "doc.tiff"
    images = [
        Image.new("RGB", (20, 10), (255, 0, 0)),
        Image.new("RGB", (20, 10), (0, 0, 255)),
    ]
    images[0].save(tiff, format="TIFF", save_all=True, append_images=images[1:])

    with utils.open_prepared_pages(tiff, "doc") as pages:
        tiff_pages = list(pages)

    assert [(p.page_number, p.page_count, p.output_prefix) for p in tiff_pages] == [
        (1, 2, "doc_page_1"),
        (2, 2, "doc_page_2"),
    ]
    assert tiff_pages[0].image.shape == (10, 20, 3)
    assert tiff_pages[0].image[0, 0].tolist() == [0, 0, 255]
    assert tiff_pages[1].image[0, 0].tolist() == [255, 0, 0]


def test_open_prepared_pages_applies_webp_exif_orientation(tmp_path: Path) -> None:
    webp = tmp_path / "photo.webp"
    image = Image.new("RGB", (80, 40), (255, 0, 0))
    exif = image.getexif()
    exif[0x0112] = 6
    image.save(webp, format="WEBP", exif=exif.tobytes())

    with utils.open_prepared_pages(webp, "photo") as pages:
        page = next(pages)

    assert page.image.shape == (80, 40, 3)


def test_open_prepared_pages_composites_transparency_onto_white(
    tmp_path: Path,
) -> None:
    png = tmp_path / "alpha.png"
    image = Image.new("RGBA", (2, 1), (0, 0, 0, 0))
    image.putpixel((0, 0), (255, 0, 0, 255))
    image.save(png, format="PNG")

    with utils.open_prepared_pages(png, "alpha") as pages:
        page = next(pages)

    assert page.image.shape == (1, 2, 3)
    assert page.image[0, 0].tolist() == [0, 0, 255]
    assert page.image[0, 1].tolist() == [255, 255, 255]


def test_open_prepared_pages_enforces_pdf_caps(tmp_path: Path) -> None:
    pdf = _make_pdf(tmp_path / "doc.pdf", page_count=3)

    with (
        pytest.raises(ValueError, match="exceeding the limit"),
        utils.open_prepared_pages(pdf, "doc", max_pdf_pages=2) as pages,
    ):
        list(pages)

    with utils.open_prepared_pages(pdf, "doc", max_pdf_edge=100) as pages:
        pdf_pages = list(pages)
    assert all(max(page.image.shape[:2]) <= 100 for page in pdf_pages)


def test_extract_page_ocr_detects_and_resets_truncation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image = _make_image(tmp_path / "card.jpg")
    page = PreparedPage(image, 1, 1, str(image), "card")
    model = SimpleNamespace(_janes_pantry_truncated=True)
    monkeypatch.setattr(run_ocr, "get_generation_model", lambda _ocr: model)

    blocks, _, _ = run_ocr.extract_page_ocr(
        page, FakeOCR([FakeResult([{"block_content": "ok", "block_label": "text"}])])
    )
    assert blocks[0].text == "ok"
    assert model._janes_pantry_truncated is False

    class TruncatingOCR(FakeOCR):
        def predict(self, img: Any, **kwargs: Any) -> list[FakeResult]:
            model._janes_pantry_truncated = True
            return super().predict(img, **kwargs)

    with pytest.raises(RuntimeError, match="max_new_tokens=12"):
        run_ocr.extract_page_ocr(page, TruncatingOCR([FakeResult([])]), max_new_tokens=12)


def test_truncation_monitor_flags_generations_without_eos() -> None:
    class FakeIds:
        def __init__(self, rows: list[list[int]]) -> None:
            self._rows = rows

        def tolist(self) -> list[list[int]]:
            return self._rows

    class FakeModel:
        config = SimpleNamespace(eos_token_id=2)
        generation_config = SimpleNamespace(eos_token_id=2)

        def generate(self, inputs: dict[str, list[list[int]]], **kwargs: Any):
            return FakeIds(inputs["rows"]), None

    paddle_patches.install_truncation_monitor_on(FakeModel)

    finished = FakeModel()
    finished.generate({"rows": [[1, 2]]}, max_new_tokens=8)
    assert not getattr(finished, "_janes_pantry_truncated", False)

    short = FakeModel()
    short.generate({"rows": [[1, 3, 4]]}, max_new_tokens=8)
    assert not getattr(short, "_janes_pantry_truncated", False)

    truncated = FakeModel()
    truncated.generate({"rows": [[1, 3, 4]]}, max_new_tokens=3)
    assert getattr(truncated, "_janes_pantry_truncated", False) is True


def test_truncation_monitor_is_idempotent_and_ignores_empty_rows() -> None:
    class FakeIds:
        def __init__(self, rows: list[list[int]]) -> None:
            self._rows = rows

        def tolist(self) -> list[list[int]]:
            return self._rows

    class FakeModel:
        config = SimpleNamespace(eos_token_id=2)
        generation_config = SimpleNamespace(eos_token_id=2)

        def generate(self, inputs: dict[str, list[list[int]]], **kwargs: Any):
            return FakeIds(inputs["rows"]), None

    paddle_patches.install_truncation_monitor_on(FakeModel)
    wrapped = FakeModel.generate
    paddle_patches.install_truncation_monitor_on(FakeModel)
    assert FakeModel.generate is wrapped

    empty = FakeModel()
    empty.generate({"rows": [[]]}, max_new_tokens=8)
    assert not getattr(empty, "_janes_pantry_truncated", False)


def test_save_ocr_result_upserts_page_and_blocks(tmp_path: Path) -> None:
    db = tmp_path / "ocr_results.db"
    first = [OcrBlock(text="first", label="text", order=1, box=(1, 2, 3, 4))]
    second = [OcrBlock(text="updated", label="text", order=1, box=(1, 2, 3, 4))]

    storage.save_ocr_result(
        db,
        input_path="/tmp/card.jpg",
        page_number=1,
        page_count=1,
        output_prefix="card",
        lines=first,
        markdown="# first\n",
    )
    storage.save_ocr_result(
        db,
        input_path="/tmp/card.jpg",
        page_number=1,
        page_count=1,
        output_prefix="card",
        lines=second,
        markdown="# updated\n",
    )

    with sqlite3.connect(db) as conn:
        pages = conn.execute(
            "SELECT input_path, page_number, text, markdown FROM ocr_pages"
        ).fetchall()
        blocks = conn.execute("SELECT text FROM ocr_blocks").fetchall()
    assert pages == [("/tmp/card.jpg", 1, "updated", "# updated\n")]
    assert blocks == [("updated",)]


def test_open_ocr_database_enables_wal_and_prunes_stale_pages(tmp_path: Path) -> None:
    db = tmp_path / "ocr_results.db"
    with storage.open_ocr_database(db) as conn:
        journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        busy_timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
    assert str(journal_mode).lower() == "wal"
    assert busy_timeout == 5000

    for page_number in (1, 2, 3):
        storage.save_ocr_result(
            db,
            input_path="/tmp/doc.pdf",
            page_number=page_number,
            page_count=3,
            output_prefix=f"doc_page_{page_number}",
            lines=[
                OcrBlock(
                    text=f"page {page_number}",
                    label="text",
                    order=1,
                    box=(0, 0, 1, 1),
                )
            ],
            markdown=f"# page {page_number}\n",
        )

    storage.save_ocr_result(
        db,
        input_path="/tmp/doc.pdf",
        page_number=1,
        page_count=1,
        output_prefix="doc",
        lines=[OcrBlock(text="fresh", label="text", order=1, box=(0, 0, 1, 1))],
        markdown="# fresh\n",
    )

    with sqlite3.connect(db) as conn:
        pages = conn.execute(
            "SELECT page_number, page_count, text FROM ocr_pages "
            "ORDER BY page_number"
        ).fetchall()
        blocks = conn.execute("SELECT text FROM ocr_blocks").fetchall()
    assert pages == [(1, 1, "fresh")]
    assert blocks == [("fresh",)]


def test_main_processes_multipage_pdf_and_continues_after_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf = _make_pdf(tmp_path / "doc.pdf", page_count=2)
    out = tmp_path / "out"
    pipeline = FakePipeline()
    monkeypatch.setattr(run_ocr, "build_ocr", lambda device: pipeline)

    rc = run_ocr.main([str(pdf), "--output-dir", str(out)])
    assert rc == 0
    assert pipeline.closed
    assert len(pipeline.calls) == 2
    for page_number in (1, 2):
        assert (out / f"doc_page_{page_number}_ocr.json").is_file()
        assert (out / f"doc_page_{page_number}_res.json").is_file()
        assert (out / f"doc_page_{page_number}.md").is_file()
        normalized = json.loads(
            (out / f"doc_page_{page_number}_ocr.json").read_text(encoding="utf-8")
        )
        assert normalized["page"] == page_number
    with sqlite3.connect(out / "ocr_results.db") as conn:
        rows = conn.execute(
            "SELECT page_number, page_count, text FROM ocr_pages ORDER BY page_number"
        ).fetchall()
    assert rows == [(1, 2, "text 1"), (2, 2, "text 2")]


def test_process_source_file_encodes_display_jpeg_for_pdf_and_skips_for_jpeg(
    tmp_path: Path,
) -> None:
    pdf_path = tmp_path / "card.pdf"
    Image.new("RGB", (120, 80), (240, 220, 250)).save(pdf_path, "PDF")

    pages = run_ocr.process_source_file(
        pdf_path, FakePipeline(), run_ocr.DEFAULT_MAX_NEW_TOKENS
    )
    assert len(pages) == 1
    assert pages[0].display_jpeg is not None
    assert pages[0].display_jpeg.startswith(b"\xff\xd8")

    jpg_path = tmp_path / "card.jpg"
    Image.new("RGB", (40, 30), (200, 100, 50)).save(jpg_path, "JPEG")
    jpg_pages = run_ocr.process_source_file(
        jpg_path, FakePipeline(), run_ocr.DEFAULT_MAX_NEW_TOKENS
    )
    assert len(jpg_pages) == 1
    assert jpg_pages[0].display_jpeg is None


def test_process_source_file_scales_boxes_when_display_jpeg_is_downscaled(
    tmp_path: Path,
) -> None:
    pdf_path = tmp_path / "large.pdf"
    Image.new("RGB", (1800, 3000), (240, 220, 250)).save(
        pdf_path, "PDF", resolution=72.0
    )

    class ScaledBoxOCR:
        def predict(self, image: Any, max_new_tokens: int = 4096) -> list[Any]:
            h, w = image.shape[:2]
            return [
                FakeResult(
                    [
                        {
                            "block_content": "Artichoke Dip",
                            "block_label": "text",
                            "block_order": 0,
                            "block_bbox": [0, 0, w, h],
                        }
                    ],
                    "# Artichoke Dip",
                )
            ]

    pages = run_ocr.process_source_file(
        pdf_path,
        ScaledBoxOCR(),
        run_ocr.DEFAULT_MAX_NEW_TOKENS,
    )
    assert len(pages) == 1
    assert pages[0].display_jpeg is not None
    with Image.open(io.BytesIO(pages[0].display_jpeg)) as display_img:
        disp_w, disp_h = display_img.size
    assert max(disp_w, disp_h) == 1800
    assert pages[0].blocks[0].box == (0, 0, disp_w, disp_h)


def test_release_vram_calls_paddle_empty_cache_when_loaded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    class FakeCuda:
        def device_count(self) -> int:
            return 1

        def empty_cache(self) -> None:
            calls.append("empty_cache")

    fake_paddle = types.SimpleNamespace(
        device=types.SimpleNamespace(cuda=FakeCuda())
    )
    monkeypatch.setitem(sys.modules, "paddle", fake_paddle)

    run_ocr.release_vram()

    assert calls == ["empty_cache"]
