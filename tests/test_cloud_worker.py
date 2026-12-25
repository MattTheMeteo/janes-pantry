"""Fast unit tests for the cloud worker client, backoff, and processing."""

import base64
import json
from typing import Any

import httpx
from PIL import Image

from janes_pantry import cloud_worker, run_ocr
from janes_pantry.models import OcrBlock, ProcessedPage


class FakeResult:
    def __init__(self, blocks: list[dict[str, object]], markdown: str) -> None:
        self.json = {"res": {"parsing_res_list": blocks}}
        self.markdown = markdown


class FakeOCR:
    def predict(self, image: Any, **kwargs: Any) -> list[FakeResult]:
        return [
            FakeResult(
                [
                    {
                        "block_content": "Grandma's Cornbread",
                        "block_label": "paragraph_title",
                        "block_order": 1,
                        "block_bbox": [0, 0, 10, 10],
                    }
                ],
                markdown="# Grandma's Cornbread\n",
            )
        ]


def test_worker_client_sets_auth_and_access_headers() -> None:
    captured_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        return httpx.Response(200, json={"job": {"id": "job-1", "filename": "a.jpg"}})

    client = cloud_worker.build_worker_client(
        "https://pantry.example.com/",
        "secret-token",
        cf_access_client_id="client-id",
        cf_access_client_secret="client-secret",
    )
    client._transport = httpx.MockTransport(handler)
    with client:
        job = cloud_worker.claim_job(client)

    assert job == {"id": "job-1", "filename": "a.jpg"}
    assert captured_headers["authorization"] == "Bearer secret-token"
    assert captured_headers["cf-access-client-id"] == "client-id"
    assert captured_headers["cf-access-client-secret"] == "client-secret"


def test_process_job_encodes_display_jpeg_for_pdf_and_skips_for_jpeg(tmp_path) -> None:
    pdf_path = tmp_path / "card.pdf"
    Image.new("RGB", (120, 80), (240, 220, 250)).save(pdf_path, "PDF")

    pages = cloud_worker.process_job(
        "card.pdf", pdf_path.read_bytes(), FakeOCR(), run_ocr.DEFAULT_MAX_NEW_TOKENS
    )
    assert len(pages) == 1
    assert pages[0].display_jpeg is not None
    assert pages[0].display_jpeg.startswith(b"\xff\xd8")

    jpg_pages = cloud_worker.process_job(
        "card.jpg", b"not-decoded-by-pil", FakeOCR(), run_ocr.DEFAULT_MAX_NEW_TOKENS
    )
    assert len(jpg_pages) == 1
    assert jpg_pages[0].display_jpeg is None


def test_complete_job_serializes_blocks_and_display_image() -> None:
    sent_body: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent_body.update(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"ok": True, "recipe_ids": ["r1"]})

    client = cloud_worker.build_worker_client("https://pantry.example.com", "tok")
    client._transport = httpx.MockTransport(handler)
    page = ProcessedPage(
        page_number=1,
        page_count=1,
        markdown="# Soup\n",
        blocks=(OcrBlock(text="Soup", label="paragraph_title", order=1, box=(1, 2, 3, 4)),),
        display_jpeg=b"\xff\xd8jpeg",
    )
    with client:
        cloud_worker.complete_job(client, "job-1", [page])

    payload = sent_body["pages"][0]
    assert payload["blocks"] == [
        {"text": "Soup", "label": "paragraph_title", "order": 1, "box": [1, 2, 3, 4]}
    ]
    assert base64.b64decode(payload["display_image_base64"]) == b"\xff\xd8jpeg"


def test_next_backoff_grows_and_caps() -> None:
    assert cloud_worker.next_backoff(5.0, base=5.0, maximum=60.0) == 7.5
    assert cloud_worker.next_backoff(50.0, base=5.0, maximum=60.0) == 60.0
