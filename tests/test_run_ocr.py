"""Fast unit tests for OCR pipeline, formats, storage, and CLI logging."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pillow_heif
import pytest
from PIL import Image

from janes_pantry import run_ocr, utils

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

    def save_to_markdown(self, path: str) -> None:
        self.saved["markdown"] = path
        Path(path).write_text(self.markdown, encoding="utf-8")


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
    images[0].save(
        path,
        "PDF",
        save_all=True,
        append_images=images[1:],
    )
    return path


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Mix - Bake  $ 350^{d} $ - 45 mins", "Mix - Bake  350° - 45 mins"),
        ("Bake 350^{\\circ} until golden", "Bake 350° until golden"),
        ("one $ 10\\frac{1}{4} $-ounce can", "one 10 1/4-ounce can"),
        ("$ \\frac{2}{3} $ cup instant potato flakes", "2/3 cup instant potato flakes"),
        ("$ 1\\frac{1}{2} $ cups minced mushrooms", "1 1/2 cups minced mushrooms"),
    ],
)
def test_normalize_ocr_text(raw: str, expected: str) -> None:
    assert run_ocr.normalize_ocr_text(raw) == expected


@pytest.mark.parametrize("value", [1, 4096])
def test_validate_max_new_tokens_accepts_positive_ints(value: int) -> None:
    assert run_ocr.validate_max_new_tokens(value) == value


@pytest.mark.parametrize("value", [0, -1, True, False, 1.5, "10", None])
def test_validate_max_new_tokens_rejects_invalid_values(value: object) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        run_ocr.validate_max_new_tokens(value)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", ["0", "-5", "abc"])
def test_parse_args_rejects_invalid_max_new_tokens(value: str) -> None:
    with pytest.raises(SystemExit) as exc_info:
        run_ocr.parse_args(["--max-new-tokens", value])
    assert exc_info.value.code == 2


def test_parse_args_accepts_multiple_images_and_token_limit() -> None:
    args = run_ocr.parse_args(["first.jpg", "second.png", "--max-new-tokens", "12"])
    assert args.images == [Path("first.jpg"), Path("second.png")]
    assert args.max_new_tokens == 12


def test_collect_images_expands_directory_recursively_and_dedupes(
    tmp_path: Path,
) -> None:
    card = _make_image(tmp_path / "recipes" / "card.jpg")
    nested = _make_image(tmp_path / "recipes" / "nested" / "scan.PNG")
    heic = _make_image(tmp_path / "recipes" / "phone.heic")
    pdf = _make_image(tmp_path / "recipes" / "scanned.pdf")
    (tmp_path / "recipes" / "notes.txt").write_text("not an image", encoding="utf-8")

    images = run_ocr.collect_images([tmp_path / "recipes", card])

    assert images == [card, nested, heic, pdf]


def test_collect_images_rejects_unsupported_and_missing_paths(
    tmp_path: Path,
) -> None:
    text_file = tmp_path / "notes.txt"
    text_file.write_text("not an image", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported input type"):
        run_ocr.collect_images([text_file])

    with pytest.raises(FileNotFoundError, match="not found"):
        run_ocr.collect_images([tmp_path / "missing.jpg"])

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with pytest.raises(ValueError, match="No supported files"):
        run_ocr.collect_images([empty_dir])


def test_build_ocr_disables_layout_block_merging(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []

    class FakePaddleOCRVL:
        def __init__(self, **kwargs: Any) -> None:
            calls.append(kwargs)
            self.kwargs = kwargs

    monkeypatch.setattr(run_ocr, "_avoid_redundant_device_copy", lambda: None)
    monkeypatch.setattr(run_ocr, "_install_truncation_monitor", lambda: None)
    monkeypatch.setattr(run_ocr, "PaddleOCRVL", FakePaddleOCRVL)

    ocr = run_ocr.build_ocr(device="cpu")

    assert isinstance(ocr, FakePaddleOCRVL)
    assert calls == [
        {
            "device": "cpu",
            "use_queues": False,
            "merge_layout_blocks": False,
        }
    ]


def test_unique_output_prefixes_handles_collisions() -> None:
    images = [
        Path("a/card.jpg"),
        Path("b/card.jpg"),
        Path("c/card_2.jpg"),
        Path("d/cover.png"),
    ]

    prefixes = run_ocr._unique_output_prefixes(images)

    assert prefixes == ["card", "card_2", "card_2_2", "cover"]
    assert len(set(prefixes)) == len(prefixes)


def test_ocr_image_extracts_blocks_and_saves_outputs(tmp_path: Path) -> None:
    image = _make_image(tmp_path / "card.jpg")
    out = tmp_path / "out"
    result = FakeResult(
        [
            {
                "block_content": "  Artichoke Dip  ",
                "block_label": "text",
                "block_order": 1,
                "block_bbox": [1, 2, 3, 4],
            },
            {"block_content": "   ", "block_label": "text", "block_order": 2},
            {"block_content": None, "block_label": "text", "block_order": 3},
            {
                "block_content": "Serve warm",
                "block_label": None,
                "block_order": None,
                "block_bbox": [],
            },
        ]
    )
    fake_ocr: Any = FakeOCR([result])

    lines = run_ocr.ocr_image(
        image,
        fake_ocr,
        output_dir=out,
        max_new_tokens=77,
        output_prefix="custom",
    )

    assert lines == [
        {
            "text": "Artichoke Dip",
            "label": "text",
            "order": 1,
            "box": [1, 2, 3, 4],
        },
        {"text": "Serve warm", "label": "", "order": None, "box": []},
    ]
    assert fake_ocr.calls == [(str(image), {"max_new_tokens": 77})]
    assert result.saved == {
        "json": str(out / "custom_res.json"),
        "markdown": str(out / "custom.md"),
    }
    normalized = json.loads((out / "custom_ocr.json").read_text(encoding="utf-8"))
    assert normalized["page"] == 1
    assert normalized["page_count"] == 1
    assert normalized["lines"] == lines
    assert (out / "custom_res.json").is_file()
    assert (out / "custom.md").is_file()

    with sqlite3.connect(out / "ocr_results.db") as conn:
        page_row = conn.execute(
            "SELECT input_path, page_number, page_count, text FROM ocr_pages"
        ).fetchone()
        block_rows = conn.execute(
            "SELECT label, block_order, bbox_json, text "
            "FROM ocr_blocks ORDER BY block_index"
        ).fetchall()
    assert page_row == (str(image), 1, 1, "Artichoke Dip\nServe warm")
    assert block_rows == [
        ("text", 1, "[1, 2, 3, 4]", "Artichoke Dip"),
        ("", None, "[]", "Serve warm"),
    ]


def test_ocr_image_reads_heic_and_saves_results(tmp_path: Path) -> None:
    heic = _make_heic(tmp_path / "card.heic")
    out = tmp_path / "out"
    result = FakeResult(
        [
            {
                "block_content": "HEIC recipe",
                "block_label": "text",
                "block_order": 1,
                "block_bbox": [0, 0, 10, 10],
            }
        ],
        markdown="# HEIC\n",
    )
    fake_ocr: Any = FakeOCR([result])

    lines = run_ocr.ocr_image(heic, fake_ocr, output_dir=out)

    assert lines[0]["text"] == "HEIC recipe"
    input_image, kwargs = fake_ocr.calls[0]
    assert isinstance(input_image, np.ndarray)
    assert input_image.shape == (60, 80, 3)
    assert int(input_image[30, 40, 2]) > 150
    assert kwargs == {"max_new_tokens": 4096}
    assert (out / "card_ocr.json").is_file()
    with sqlite3.connect(out / "ocr_results.db") as conn:
        assert conn.execute(
            "SELECT input_path, page_number, page_count FROM ocr_pages"
        ).fetchone() == (str(heic), 1, 1)


def test_open_prepared_pages_renders_multipage_pdf(tmp_path: Path) -> None:
    pdf = _make_pdf(tmp_path / "doc.pdf", page_count=2)

    with utils.open_prepared_pages(pdf, "doc") as pages:
        prepared = list(pages)

    assert [
        (page.page_number, page.page_count, page.output_prefix) for page in prepared
    ] == [(1, 2, "doc_page_1"), (2, 2, "doc_page_2")]
    assert all(page.source_path == pdf for page in prepared)
    assert all(
        isinstance(page.image, np.ndarray)
        and page.image.ndim == 3
        and page.image.shape[2] == 3
        for page in prepared
    )


def test_ocr_image_rejects_unexpected_result_count(tmp_path: Path) -> None:
    image = _make_image(tmp_path / "card.jpg")

    with pytest.raises(RuntimeError, match="returned 0 results"):
        run_ocr.ocr_image(image, FakeOCR([]))  # type: ignore[arg-type]

    with pytest.raises(RuntimeError, match="returned 2 results"):
        run_ocr.ocr_image(image, FakeOCR([FakeResult([]), FakeResult([])]))  # type: ignore[arg-type]


def test_ocr_image_resets_stale_truncation_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image = _make_image(tmp_path / "card.jpg")
    model = SimpleNamespace(_janes_pantry_truncated=True)
    monkeypatch.setattr(run_ocr, "_get_generation_model", lambda _ocr: model)
    fake_ocr: Any = FakeOCR(
        [FakeResult([{"block_content": "ok", "block_label": "text"}])]
    )

    lines = run_ocr.ocr_image(image, fake_ocr)

    assert lines[0]["text"] == "ok"
    assert model._janes_pantry_truncated is False


def test_ocr_image_raises_on_truncation_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image = _make_image(tmp_path / "card.jpg")
    out = tmp_path / "out"
    model = SimpleNamespace(_janes_pantry_truncated=False)
    monkeypatch.setattr(run_ocr, "_get_generation_model", lambda _ocr: model)

    class TruncatingOCR(FakeOCR):
        def predict(self, image: Any, **kwargs: Any) -> list[FakeResult]:
            model._janes_pantry_truncated = True
            return super().predict(image, **kwargs)

    with pytest.raises(RuntimeError, match="max_new_tokens=12"):
        run_ocr.ocr_image(
            image,
            TruncatingOCR([FakeResult([])]),  # type: ignore[arg-type]
            output_dir=out,
            max_new_tokens=12,
        )
    assert not out.exists()


def test_truncation_monitor_flags_generations_without_eos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeIds:
        def __init__(self, rows: list[list[int]]) -> None:
            self._rows = rows

        def tolist(self) -> list[list[int]]:
            return self._rows

    class FakeConfig:
        eos_token_id = 2

    class FakeGenerationConfig:
        eos_token_id = 2

    class FakeModel:
        config = FakeConfig()
        generation_config = FakeGenerationConfig()

        def generate(self, inputs: dict[str, list[list[int]]], **kwargs: Any):
            return FakeIds(inputs["rows"]), None

    monkeypatch.setattr(utils, "PaddleOCRVLForConditionalGeneration", FakeModel)
    monkeypatch.setattr(utils, "_truncation_monitor_installed", False)
    run_ocr._install_truncation_monitor()

    finished = FakeModel()
    finished.generate({"rows": [[1, 2]]}, max_new_tokens=8)
    assert not getattr(finished, "_janes_pantry_truncated", False)

    truncated = FakeModel()
    truncated.generate({"rows": [[1, 3, 4]]}, max_new_tokens=8)
    assert getattr(truncated, "_janes_pantry_truncated", False) is True

    unchecked = FakeModel()
    unchecked.generate({"rows": [[1, 2, 3]]})
    assert not getattr(unchecked, "_janes_pantry_truncated", False)


def test_save_ocr_result_upserts_page_and_blocks(tmp_path: Path) -> None:
    db = tmp_path / "ocr_results.db"
    first = [{"text": "first", "label": "text", "order": 1, "box": [1, 2, 3, 4]}]
    second = [{"text": "updated", "label": "text", "order": 1, "box": [1, 2, 3, 4]}]

    utils.save_ocr_result(
        db,
        input_path="/tmp/card.jpg",
        page_number=1,
        page_count=1,
        output_prefix="card",
        lines=first,
        markdown="# first\n",
    )
    utils.save_ocr_result(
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


def test_main_processes_multipage_pdf_and_saves_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = _make_pdf(tmp_path / "doc.pdf", page_count=2)
    out = tmp_path / "out"
    pipeline = FakePipeline()
    monkeypatch.setattr(run_ocr, "build_ocr", lambda device: pipeline)

    rc = run_ocr.main([str(pdf), "--output-dir", str(out)])

    assert rc == 0
    assert pipeline.closed
    assert len(pipeline.calls) == 2
    assert all(isinstance(image, np.ndarray) for image, _ in pipeline.calls)
    for page_number in (1, 2):
        assert (out / f"doc_page_{page_number}_ocr.json").is_file()
        assert (out / f"doc_page_{page_number}_res.json").is_file()
        assert (out / f"doc_page_{page_number}.md").is_file()
    with sqlite3.connect(out / "ocr_results.db") as conn:
        rows = conn.execute(
            "SELECT page_number, page_count, input_path, text "
            "FROM ocr_pages ORDER BY page_number"
        ).fetchall()
    assert rows == [
        (1, 2, str(pdf), "text 1"),
        (2, 2, str(pdf), "text 2"),
    ]
    logs = list(out.glob("ocr_log_*.log"))
    assert len(logs) == 1
    log_text = logs[0].read_text(encoding="utf-8")
    assert "Processing page 1/2" in log_text
    assert "Processing page 2/2" in log_text
    assert "2 page(s) succeeded, 0 failed" in log_text
    captured = capsys.readouterr()
    assert "2 page(s) succeeded, 0 failed" in captured.err
    assert "Saved JSON, Markdown, and SQLite to" in captured.out


def test_main_processes_batch_continues_after_failure_and_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    good = _make_image(tmp_path / "good.jpg")
    bad = _make_image(tmp_path / "bad.jpg")
    second = _make_image(tmp_path / "second.jpg")
    out = tmp_path / "out"
    pipeline = FakePipeline()
    calls: list[tuple[Path, dict[str, Any]]] = []

    def fake_build_ocr(device: str) -> Any:
        assert device == "gpu:0"
        return pipeline

    def fake_ocr_page(
        page: utils.PreparedPage, ocr: Any, **kwargs: Any
    ) -> list[dict[str, object]]:
        assert ocr is pipeline
        calls.append((page.source_path, kwargs))
        if page.source_path == bad:
            raise RuntimeError("synthetic failure")
        return [{"text": f"ok {page.source_path.name}", "label": "text"}]

    monkeypatch.setattr(run_ocr, "build_ocr", fake_build_ocr)
    monkeypatch.setattr(run_ocr, "_ocr_prepared_page", fake_ocr_page)

    rc = run_ocr.main([str(good), str(bad), str(second), "--output-dir", str(out)])

    assert rc == 1
    assert pipeline.closed
    assert [path for path, _ in calls] == [good, bad, second]
    assert all(kwargs["max_new_tokens"] == 4096 for _, kwargs in calls)
    assert all(kwargs["output_dir"] == out for _, kwargs in calls)

    captured = capsys.readouterr()
    assert "Processing image 1/3:" in captured.err
    assert "Processing image 2/3:" in captured.err
    assert "Processing image 3/3:" in captured.err
    assert f"Page failed ({bad}):" in captured.err
    assert "RuntimeError: synthetic failure" in captured.err
    assert "Traceback (most recent call last):" in captured.err
    assert "2 page(s) succeeded, 1 failed" in captured.err
    assert "1 page(s) failed" in captured.err
    assert "ok good.jpg" in captured.out
    assert "ok second.jpg" in captured.out
    assert "Saved JSON, Markdown, and SQLite to" in captured.out
    assert "Log file:" in captured.out

    logs = list(out.glob("ocr_log_*.log"))
    assert len(logs) == 1
    log_text = logs[0].read_text(encoding="utf-8")
    assert f"Page failed ({bad})" in log_text
    assert "RuntimeError: synthetic failure" in log_text
    assert "Traceback (most recent call last):" in log_text


def test_main_logs_input_startup_and_pdf_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "missing.jpg"
    input_out = tmp_path / "input_out"
    rc = run_ocr.main([str(missing), "--output-dir", str(input_out)])
    captured = capsys.readouterr()
    assert rc == 2
    assert "Input validation failed" in captured.err
    assert str(missing) in captured.err
    input_log = next(input_out.glob("ocr_log_*.log")).read_text(encoding="utf-8")
    assert "Input validation failed" in input_log
    assert str(missing) in input_log

    image = _make_image(tmp_path / "card.jpg")

    def failing_build_ocr(device: str) -> Any:
        raise RuntimeError(f"cannot initialize on {device}")

    monkeypatch.setattr(run_ocr, "build_ocr", failing_build_ocr)
    startup_out = tmp_path / "startup_out"
    rc = run_ocr.main([str(image), "--device", "cpu", "--output-dir", str(startup_out)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "Failed to initialize OCR pipeline: cannot initialize on cpu" in captured.err
    assert "Traceback (most recent call last):" in captured.err
    startup_log = next(startup_out.glob("ocr_log_*.log")).read_text(encoding="utf-8")
    assert "Failed to initialize OCR pipeline" in startup_log
    assert "Traceback (most recent call last):" in startup_log

    bad_pdf = tmp_path / "bad.pdf"
    bad_pdf.write_bytes(b"not a pdf")
    pipeline = FakePipeline()
    monkeypatch.setattr(run_ocr, "build_ocr", lambda device: pipeline)
    pdf_out = tmp_path / "pdf_out"
    rc = run_ocr.main([str(bad_pdf), "--output-dir", str(pdf_out)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "Image failed (1/1)" in captured.err
    assert "Traceback (most recent call last):" in captured.err
    pdf_log = next(pdf_out.glob("ocr_log_*.log")).read_text(encoding="utf-8")
    assert "Image failed (1/1)" in pdf_log
    assert "Traceback (most recent call last):" in pdf_log
