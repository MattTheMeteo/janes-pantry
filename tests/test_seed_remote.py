"""Fast tests for the remote seed helper SQL generation and skip-existing logic."""

import hashlib
import re
from pathlib import Path
from typing import Any

import niquests
from http_mock import mock_response, mount_mock, request_json, request_path

from janes_pantry import IMAGE_SUFFIXES, run_ocr, seed_remote
from janes_pantry.models import OcrBlock, ProcessedPage


def test_safe_filename() -> None:
    assert (
        seed_remote._safe_filename("Grandma's soup (1).jpg") == "Grandma_s_soup__1_.jpg"
    )


def test_page_statements_upsert_without_deleting_recipe() -> None:
    page = ProcessedPage(
        page_number=2,
        page_count=3,
        markdown="# Soup",
        blocks=(
            OcrBlock(
                text="Soup",
                label="paragraph_title",
                order=1,
                box=(1, 2, 3, 4),
            ),
        ),
    )
    statements = seed_remote._page_statements(
        recipe_id="seed-123",
        source_filename="card.jpg",
        original_key="originals/seed/abc/card.jpg",
        display_key="display/seed/abc/card_p2.jpg",
        page=page,
        author="Jane Moore's sister",
        meal_type="Appetizers",
        box="brown",
    )

    # Must upsert via ON CONFLICT rather than DELETE FROM recipes (which would
    # ON DELETE CASCADE family edits and comments).
    assert not any(stmt["sql"].startswith("DELETE FROM recipes ") for stmt in statements)
    assert "ON CONFLICT(id) DO UPDATE SET" in statements[0]["sql"]
    assert statements[0]["params"][:8] == [
        "seed-123",
        "Soup",
        "Jane Moore's sister",
        "Appetizers",
        "brown",
        "card.jpg",
        "originals/seed/abc/card.jpg",
        "display/seed/abc/card_p2.jpg",
    ]
    assert statements[0]["params"][10:12] == [2, 3]
    assert statements[1]["sql"].startswith("DELETE FROM recipe_blocks")
    assert statements[2]["sql"].startswith("INSERT INTO recipe_blocks")
    assert statements[2]["params"] == [
        "seed-123",
        0,
        "paragraph_title",
        1,
        "[1, 2, 3, 4]",
        "Soup",
    ]


def test_seed_file_skips_existing_without_r2_or_ocr(tmp_path: Path) -> None:
    image = tmp_path / "card.jpg"
    payload = b"already-seeded-bytes"
    image.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    existing_id = f"seed-{digest[:32]}"

    called = False

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        nonlocal called
        called = True
        return mock_response(200, json_body={"success": True})

    class ShouldNotRunOCR:
        def predict(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("OCR should not run when file is skipped")

    client = mount_mock(seed_remote.build_cloudflare_client("token"), handler)
    with client:
        count = seed_remote.seed_file(
            client,
            image,
            ShouldNotRunOCR(),
            account_id="acct",
            database_id="db",
            bucket="bucket",
            max_new_tokens=100,
            existing_ids={existing_id},
        )

    assert count == 0
    assert called is False


def _seed_id(payload: bytes) -> str:
    return f"seed-{hashlib.sha256(payload).hexdigest()[:32]}"


def _client_with_handler(handler: Any) -> niquests.Session:
    return mount_mock(seed_remote.build_cloudflare_client("token"), handler)


def _single_page(page_number: int = 1, page_count: int = 1) -> ProcessedPage:
    return ProcessedPage(
        page_number=page_number,
        page_count=page_count,
        markdown="# Soup",
        blocks=(
            OcrBlock(
                text="Soup",
                label="paragraph_title",
                order=1,
                box=(1, 2, 3, 4),
            ),
        ),
    )


def test_overwrite_existing_refuses_edited_recipes_unless_forced(
    tmp_path: Path, monkeypatch: Any
) -> None:
    image = tmp_path / "card.jpg"
    payload = b"edited-recipe"
    image.write_bytes(payload)
    recipe_id = _seed_id(payload)

    calls: list[niquests.PreparedRequest] = []
    warnings: list[str] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        calls.append(request)
        return mock_response(200, json_body={"success": True})

    class ShouldNotRunOCR:
        def predict(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("OCR should not run for family-edited recipes")

    monkeypatch.setattr(
        seed_remote.logger,
        "warning",
        lambda message, *args: warnings.append(message % args),
    )

    client = _client_with_handler(handler)
    with client:
        count = seed_remote.seed_file(
            client,
            image,
            ShouldNotRunOCR(),
            account_id="acct",
            database_id="db",
            bucket="bucket",
            max_new_tokens=100,
            existing_ids={recipe_id: 1},
            edited_ids={recipe_id},
            overwrite_existing=True,
        )

    assert count == 0
    assert calls == []
    assert warnings and "family-edited" in warnings[0]
    assert recipe_id in warnings[0]


def test_force_overwrite_edited_rewrites_recipe(
    tmp_path: Path, monkeypatch: Any
) -> None:
    image = tmp_path / "card.jpg"
    payload = b"edited-recipe"
    image.write_bytes(payload)
    recipe_id = _seed_id(payload)

    monkeypatch.setattr(
        run_ocr,
        "process_source_file",
        lambda source_path, ocr, max_new_tokens: [_single_page()],
    )
    requests: list[niquests.PreparedRequest] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        requests.append(request)
        return mock_response(200, json_body={"success": True})

    client = _client_with_handler(handler)
    with client:
        count = seed_remote.seed_file(
            client,
            image,
            object(),
            account_id="acct",
            database_id="db",
            bucket="bucket",
            max_new_tokens=100,
            existing_ids={recipe_id: 1},
            edited_ids={recipe_id},
            overwrite_existing=True,
            force_overwrite_edited=True,
        )

    assert count == 1
    assert any(request.method == "PUT" for request in requests)
    batch_bodies = [
        request_json(request)
        for request in requests
        if request.method == "POST"
    ]
    assert batch_bodies
    statement_params = batch_bodies[0]["batch"][0]["params"]
    assert statement_params[0] == recipe_id


def test_partial_multipage_pdf_seeds_only_missing_pages(
    tmp_path: Path, monkeypatch: Any
) -> None:
    pdf_path = tmp_path / "cards.pdf"
    payload = b"multi-page-pdf-bytes"
    pdf_path.write_bytes(payload)
    base_id = _seed_id(payload)

    pages = [_single_page(page_number=i, page_count=3) for i in range(1, 4)]
    monkeypatch.setattr(
        run_ocr,
        "process_source_file",
        lambda source_path, ocr, max_new_tokens: pages,
    )
    requests: list[niquests.PreparedRequest] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        requests.append(request)
        return mock_response(200, json_body={"success": True})

    existing_ids = {f"{base_id}-p1": 3}
    client = _client_with_handler(handler)
    with client:
        count = seed_remote.seed_file(
            client,
            pdf_path,
            object(),
            account_id="acct",
            database_id="db",
            bucket="bucket",
            max_new_tokens=100,
            existing_ids=existing_ids,
        )

    assert count == 2
    seeded_ids = {
        request_json(request)["batch"][0]["params"][0]
        for request in requests
        if request.method == "POST"
    }
    assert seeded_ids == {f"{base_id}-p2", f"{base_id}-p3"}
    assert existing_ids[f"{base_id}-p2"] == 3
    assert existing_ids[f"{base_id}-p3"] == 3


def test_seed_file_runs_ocr_before_r2_and_avoids_upload_on_failure(
    tmp_path: Path, monkeypatch: Any
) -> None:
    image = tmp_path / "card.jpg"
    image.write_bytes(b"ocr-order")

    events: list[str] = []

    def fake_process_source_file(
        source_path: Path, ocr: Any, max_new_tokens: int
    ) -> list[ProcessedPage]:
        events.append("ocr")
        return [_single_page()]

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        events.append(f"{request.method} {request_path(request)}")
        return mock_response(200, json_body={"success": True})

    monkeypatch.setattr(run_ocr, "process_source_file", fake_process_source_file)
    client = _client_with_handler(handler)
    with client:
        count = seed_remote.seed_file(
            client,
            image,
            object(),
            account_id="acct",
            database_id="db",
            bucket="bucket",
            max_new_tokens=100,
        )
    assert count == 1
    assert events[0] == "ocr"
    assert events[1].startswith("PUT ")

    events.clear()

    def failing_process_source_file(
        source_path: Path, ocr: Any, max_new_tokens: int
    ) -> list[ProcessedPage]:
        events.append("ocr")
        raise RuntimeError("OCR failed")

    monkeypatch.setattr(run_ocr, "process_source_file", failing_process_source_file)
    client = _client_with_handler(handler)
    with client:
        try:
            seed_remote.seed_file(
                client,
                image,
                object(),
                account_id="acct",
                database_id="db",
                bucket="bucket",
                max_new_tokens=100,
            )
        except RuntimeError:
            pass
        else:
            raise AssertionError("Expected OCR failure")
    assert events == ["ocr"]


def test_duplicate_identical_files_in_one_run_only_processed_once(
    tmp_path: Path, monkeypatch: Any
) -> None:
    first = tmp_path / "first.jpg"
    second = tmp_path / "second.jpg"
    payload = b"duplicate-bytes"
    first.write_bytes(payload)
    second.write_bytes(payload)

    ocr_calls = 0

    def fake_process_source_file(
        source_path: Path, ocr: Any, max_new_tokens: int
    ) -> list[ProcessedPage]:
        nonlocal ocr_calls
        ocr_calls += 1
        return [_single_page()]

    monkeypatch.setattr(run_ocr, "process_source_file", fake_process_source_file)
    client = _client_with_handler(
        lambda request: mock_response(200, json_body={"success": True})
    )
    existing_ids: dict[str, int] = {}
    with client:
        first_count = seed_remote.seed_file(
            client,
            first,
            object(),
            account_id="acct",
            database_id="db",
            bucket="bucket",
            max_new_tokens=100,
            existing_ids=existing_ids,
        )
        second_count = seed_remote.seed_file(
            client,
            second,
            object(),
            account_id="acct",
            database_id="db",
            bucket="bucket",
            max_new_tokens=100,
            existing_ids=existing_ids,
        )

    assert first_count == 1
    assert second_count == 0
    assert ocr_calls == 1


def test_main_defers_build_ocr_when_all_files_are_skipped(
    tmp_path: Path, monkeypatch: Any
) -> None:
    image = tmp_path / "card.jpg"
    payload = b"already-there"
    image.write_bytes(payload)
    recipe_id = _seed_id(payload)

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        return mock_response(
            200,
            json_body={
                "success": True,
                "result": [
                    {
                        "results": [
                            {"id": recipe_id, "source_page_count": 1},
                        ]
                    }
                ],
            },
        )

    client = _client_with_handler(handler)
    monkeypatch.setattr(
        seed_remote,
        "build_cloudflare_client",
        lambda *args, **kwargs: client,
    )

    def fail_build_ocr(**kwargs: Any) -> Any:
        raise AssertionError("PaddleOCR should not be loaded when all files skip")

    monkeypatch.setattr(run_ocr, "build_ocr", fail_build_ocr)

    rc = seed_remote.main(
        [
            str(image),
            "--account-id",
            "acct",
            "--database-id",
            "db",
            "--token",
            "token",
        ]
    )

    assert rc == 0


def test_cloudflare_request_retries_429_5xx_and_transport_errors(
    monkeypatch: Any,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(seed_remote.time, "sleep", sleeps.append)

    responses = [
        mock_response(429, text="rate limited"),
        mock_response(503, text="unavailable"),
        mock_response(200, json_body={"ok": True}),
    ]
    calls = 0

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        nonlocal calls
        response = responses[calls]
        calls += 1
        return response

    client = _client_with_handler(handler)
    with client:
        result = seed_remote._cloudflare_request(client, "/test")

    assert result == {"ok": True}
    assert calls == 3
    assert sleeps == [0.5, 1.0]

    transport_calls = 0
    sleeps.clear()

    def transport_handler(request: niquests.PreparedRequest) -> niquests.Response:
        nonlocal transport_calls
        transport_calls += 1
        if transport_calls == 1:
            raise niquests.ConnectionError("boom", request=request)
        return mock_response(200, json_body={"ok": True})

    client = _client_with_handler(transport_handler)
    with client:
        result = seed_remote._cloudflare_request(client, "/test")

    assert result == {"ok": True}
    assert transport_calls == 2
    assert sleeps == [0.5]


def test_cloudflare_request_gives_up_after_bounded_retries(
    monkeypatch: Any,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(seed_remote.time, "sleep", sleeps.append)
    attempts = 0

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        nonlocal attempts
        attempts += 1
        return mock_response(500, text="server error")

    client = _client_with_handler(handler)
    with client:
        try:
            seed_remote._cloudflare_request(client, "/test")
        except RuntimeError as exc:
            assert "500" in str(exc)
        else:
            raise AssertionError("Expected retry exhaustion to raise")

    assert attempts == 3
    assert sleeps == [0.5, 1.0]


def test_content_type_covers_all_supported_suffixes() -> None:
    assert seed_remote._CONTENT_TYPES.keys() >= IMAGE_SUFFIXES
    assert seed_remote._content_type(Path("card.webp")) == "image/webp"
    assert seed_remote._content_type(Path("card.png")) == "image/png"
    assert seed_remote._content_type(Path("card.tiff")) == "image/tiff"


def test_page_statements_use_utc_z_timestamps() -> None:
    statements = seed_remote._page_statements(
        recipe_id="seed-123",
        source_filename="card.jpg",
        original_key="originals/seed/abc/card.jpg",
        display_key="",
        page=_single_page(),
    )
    created_at = statements[0]["params"][12]
    updated_at = statements[0]["params"][13]

    assert created_at == updated_at
    assert re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", created_at
    )


def test_normalize_box_and_meal_type() -> None:
    assert seed_remote.normalize_box("") == ""
    assert seed_remote.normalize_box(" Brown ") == "brown"
    assert seed_remote.normalize_box("GREEN") == "green"
    try:
        seed_remote.normalize_box("blue")
    except ValueError as exc:
        assert "brown" in str(exc) and "green" in str(exc)
    else:
        raise AssertionError("Expected invalid box to raise ValueError")

    assert seed_remote.normalize_meal_type("  Appetizers  ") == "Appetizers"
    try:
        seed_remote.normalize_meal_type("x" * (seed_remote.MAX_MEAL_TYPE_LENGTH + 1))
    except ValueError as exc:
        assert str(seed_remote.MAX_MEAL_TYPE_LENGTH) in str(exc)
    else:
        raise AssertionError("Expected overly long meal_type to raise ValueError")


def test_main_releases_vram_between_files_and_passes_metadata(
    tmp_path: Path, monkeypatch: Any
) -> None:
    first = tmp_path / "01_dip.jpg"
    second = tmp_path / "02_wings.jpg"
    first.write_bytes(b"first-recipe")
    second.write_bytes(b"second-recipe")

    events: list[str] = []
    seen_metadata: list[tuple[str, str]] = []

    class DummyOCR:
        def close(self) -> None:
            events.append("close")

    def fake_seed_file(
        client: niquests.Session,
        image_path: Path,
        ocr: Any,
        **kwargs: Any,
    ) -> int:
        events.append(f"seed:{image_path.name}")
        seen_metadata.append((kwargs["meal_type"], kwargs["box"]))
        if image_path == second:
            raise RuntimeError("boom")
        return 1

    client = _client_with_handler(
        lambda request: mock_response(200, json_body={"success": True, "result": []})
    )
    monkeypatch.setattr(seed_remote, "build_cloudflare_client", lambda *a, **k: client)
    monkeypatch.setattr(run_ocr, "build_ocr", lambda **kwargs: DummyOCR())
    monkeypatch.setattr(seed_remote, "seed_file", fake_seed_file)
    monkeypatch.setattr(
        run_ocr, "release_vram", lambda: events.append("release_vram")
    )

    rc = seed_remote.main(
        [
            str(first),
            str(second),
            "--account-id",
            "acct",
            "--database-id",
            "db",
            "--token",
            "token",
            "--box",
            "BROWN",
            "--meal-type",
            "Appetizers",
        ]
    )

    assert rc == 1
    assert seen_metadata == [("Appetizers", "brown"), ("Appetizers", "brown")]
    assert events == [
        "seed:01_dip.jpg",
        "release_vram",
        "seed:02_wings.jpg",
        "release_vram",
        "close",
    ]
