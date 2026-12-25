"""Fast tests for the remote seed helper SQL generation and skip-existing logic."""

import hashlib
from pathlib import Path
from typing import Any

import httpx

from janes_pantry import seed_remote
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
    )

    # Must upsert via ON CONFLICT rather than DELETE FROM recipes (which would
    # ON DELETE CASCADE family edits and comments).
    assert not any(stmt["sql"].startswith("DELETE FROM recipes ") for stmt in statements)
    assert "ON CONFLICT(id) DO UPDATE SET" in statements[0]["sql"]
    assert statements[0]["params"][:6] == [
        "seed-123",
        "Soup",
        "Jane Moore's sister",
        "card.jpg",
        "originals/seed/abc/card.jpg",
        "display/seed/abc/card_p2.jpg",
    ]
    assert statements[0]["params"][8:10] == [2, 3]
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

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={"success": True})

    class ShouldNotRunOCR:
        def predict(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("OCR should not run when file is skipped")

    client = seed_remote.build_cloudflare_client("token")
    client._transport = httpx.MockTransport(handler)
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
