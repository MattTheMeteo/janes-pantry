"""Fast unit tests for the cloud worker client, backoff, and processing."""

import base64
import io
import sys
import types
from typing import Any

import niquests
import pytest
from http_mock import mock_response, mount_mock, request_json, request_path
from PIL import Image

from janes_pantry import cloud_worker, run_ocr
from janes_pantry.models import OcrBlock, ProcessedPage


class FakeResult:
    def __init__(self, blocks: list[dict[str, object]], markdown: str) -> None:
        self.json = {"res": {"parsing_res_list": blocks}}
        self.markdown = markdown


class FakeOCR:
    def __init__(self) -> None:
        self.closed = False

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

    def close(self) -> None:
        self.closed = True


def _jpeg_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 100, 50)).save(buffer, "JPEG")
    return buffer.getvalue()


def _install_mock_worker_client(monkeypatch: Any, handler: Any) -> None:
    def fake_build_client(*args: Any, **kwargs: Any) -> niquests.Session:
        return mount_mock(
            niquests.Session(base_url="https://pantry.example.com"),
            handler,
        )

    monkeypatch.setattr(cloud_worker, "build_worker_client", fake_build_client)


def _clear_worker_env(monkeypatch: Any) -> None:
    for name in (
        "WORKER_TOKEN",
        "CF_ACCESS_CLIENT_ID",
        "CF_ACCESS_CLIENT_SECRET",
    ):
        monkeypatch.delenv(name, raising=False)


def test_worker_client_sets_auth_and_access_headers() -> None:
    captured_headers: dict[str, str] = {}

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        captured_headers.update(
            {k.lower(): v for k, v in request.headers.items()}
        )
        return mock_response(
            200, json_body={"job": {"id": "job-1", "filename": "a.jpg"}}
        )

    client = mount_mock(
        cloud_worker.build_worker_client(
            "https://pantry.example.com/",
            "secret-token",
            cf_access_client_id="client-id",
            cf_access_client_secret="client-secret",
        ),
        handler,
    )
    with client:
        job = cloud_worker.claim_job(client)

    assert job == {"id": "job-1", "filename": "a.jpg"}
    assert captured_headers["authorization"] == "Bearer secret-token"
    assert captured_headers["cf-access-client-id"] == "client-id"
    assert captured_headers["cf-access-client-secret"] == "client-secret"


@pytest.mark.parametrize(
    ("client_id", "client_secret"),
    [("only-id", None), (None, "only-secret")],
)
def test_worker_client_rejects_half_configured_cf_access(
    client_id: str | None, client_secret: str | None
) -> None:
    with pytest.raises(ValueError, match="CF_ACCESS_CLIENT_ID"):
        cloud_worker.build_worker_client(
            "https://pantry.example.com",
            "token",
            cf_access_client_id=client_id,
            cf_access_client_secret=client_secret,
        )


@pytest.mark.parametrize("status", [401, 403, 302])
def test_claim_job_flags_auth_and_cloudflare_redirect(
    status: int, caplog: pytest.LogCaptureFixture
) -> None:
    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        headers = {"location": "https://team.cloudflareaccess.com/login"} if status == 302 else {}
        return mock_response(status, headers=headers, json_body={"error": "nope"})

    client = mount_mock(
        cloud_worker.build_worker_client("https://pantry.example.com", "tok"),
        handler,
    )
    with (
        client,
        caplog.at_level("ERROR", logger="janes_pantry"),
        pytest.raises(cloud_worker.WorkerAuthError),
    ):
        cloud_worker.claim_job(client)

    logged = caplog.text
    assert "Cloudflare Access" in logged
    assert "CF_ACCESS_CLIENT_ID" in logged or "WORKER_TOKEN" in logged


def test_claim_job_503_is_fatal() -> None:
    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        return mock_response(
            503, json_body={"error": "WORKER_TOKEN is not configured"}
        )

    client = mount_mock(
        cloud_worker.build_worker_client("https://pantry.example.com", "tok"),
        handler,
    )
    with client, pytest.raises(cloud_worker.WorkerFatalError):
        cloud_worker.claim_job(client)


def test_validate_worker_url_allows_https_and_local_http() -> None:
    assert (
        cloud_worker.validate_worker_url("https://pantry.example.com")
        == "https://pantry.example.com"
    )
    assert cloud_worker.validate_worker_url("http://localhost:8787")
    assert cloud_worker.validate_worker_url("http://127.0.0.1:8787")
    assert cloud_worker.validate_worker_url("http://[::1]:8787")
    assert cloud_worker.validate_worker_url(
        "http://pantry.example.com", allow_insecure_http=True
    )
    with pytest.raises(ValueError, match="Refusing insecure http"):
        cloud_worker.validate_worker_url("http://pantry.example.com")
    with pytest.raises(ValueError, match="Unsupported"):
        cloud_worker.validate_worker_url("ftp://pantry.example.com")


def test_main_rejects_insecure_remote_http(monkeypatch: Any) -> None:
    _clear_worker_env(monkeypatch)
    build_calls: list[str] = []
    monkeypatch.setattr(
        cloud_worker.run_ocr,
        "build_ocr",
        lambda *, device: build_calls.append(device),
    )

    result = cloud_worker.main(
        [
            "--url",
            "http://pantry.example.com",
            "--token",
            "tok",
            "--once",
        ]
    )

    assert result == 2
    assert build_calls == []


def test_main_rejects_half_configured_cf_access(monkeypatch: Any) -> None:
    _clear_worker_env(monkeypatch)
    build_calls: list[str] = []
    monkeypatch.setattr(
        cloud_worker.run_ocr,
        "build_ocr",
        lambda *, device: build_calls.append(device),
    )

    result = cloud_worker.main(
        [
            "--url",
            "https://pantry.example.com",
            "--token",
            "tok",
            "--cf-access-client-id",
            "only-id",
            "--once",
        ]
    )

    assert result == 2
    assert build_calls == []


def test_parse_args_tracks_cli_secrets_and_uses_env(monkeypatch: Any) -> None:
    _clear_worker_env(monkeypatch)
    monkeypatch.setenv("WORKER_TOKEN", "env-token")
    env_args = cloud_worker.parse_args(["--url", "https://pantry.example.com"])
    assert env_args.token == "env-token"
    assert env_args.cli_secrets == []

    cli_args = cloud_worker.parse_args(
        [
            "--url",
            "https://pantry.example.com",
            "--token",
            "cli-token",
            "--cf-access-client-secret",
            "cli-secret",
        ]
    )
    assert cli_args.token == "cli-token"
    assert cli_args.cli_secrets == ["--token", "--cf-access-client-secret"]


def test_build_ocr_failure_does_not_claim_or_fail_jobs(monkeypatch: Any) -> None:
    _clear_worker_env(monkeypatch)
    monkeypatch.setattr(
        cloud_worker.run_ocr,
        "build_ocr",
        lambda *, device: (_ for _ in ()).throw(RuntimeError("CUDA unavailable")),
    )
    requests: list[tuple[str, str]] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        requests.append((request.method or "", request_path(request)))
        return mock_response(200, json_body={"job": None})

    _install_mock_worker_client(monkeypatch, handler)

    result = cloud_worker.main(
        [
            "--url",
            "https://pantry.example.com",
            "--token",
            "tok",
            "--once",
        ]
    )

    assert result == 1
    assert requests == []


def test_download_source_retries_transport_and_retryable_status() -> None:
    requests: list[str] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        requests.append(request_path(request))
        if len(requests) == 1:
            raise niquests.ConnectionError("network down", request=request)
        if len(requests) == 2:
            return mock_response(429, json_body={"error": "slow down"})
        return mock_response(200, content=b"source-bytes")

    client = mount_mock(
        cloud_worker.build_worker_client("https://pantry.example.com", "tok"),
        handler,
    )
    with client:
        data = cloud_worker.download_source(
            client, "job-1", retry_backoff=0.0
        )

    assert data == b"source-bytes"
    assert len(requests) == 3


def test_download_source_to_path_streams_and_retries(tmp_path: Any) -> None:
    requests: list[str] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        requests.append(request_path(request))
        if len(requests) == 1:
            return mock_response(503, json_body={"error": "busy"})
        return mock_response(200, content=b"streamed-upload")

    destination = tmp_path / "upload.jpg"
    client = mount_mock(
        cloud_worker.build_worker_client("https://pantry.example.com", "tok"),
        handler,
    )
    with client:
        result = cloud_worker.download_source_to_path(
            client, "job-1", destination, retry_backoff=0.0
        )

    assert result == destination
    assert destination.read_bytes() == b"streamed-upload"
    assert len(requests) == 2


def test_job_endpoints_reject_empty_id_and_quote_job_id(tmp_path: Any) -> None:
    raw_paths: list[str] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        raw_paths.append(request.path_url)
        return mock_response(200, content=b"ok")

    client = mount_mock(
        cloud_worker.build_worker_client("https://pantry.example.com", "tok"),
        handler,
    )
    with client:
        with pytest.raises(ValueError, match="valid id"):
            cloud_worker.download_source(client, "")
        with pytest.raises(ValueError, match="valid id"):
            cloud_worker.complete_job(client, "   ", [])
        with pytest.raises(ValueError, match="valid id"):
            cloud_worker.fail_job(client, "", "boom")
        cloud_worker.download_source_to_path(
            client, "job/1?x", tmp_path / "source.bin"
        )

    assert raw_paths == ["/api/worker/jobs/job%2F1%3Fx/source"]


def test_complete_job_retries_5xx_and_429() -> None:
    requests: list[dict[str, Any]] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        requests.append(request_json(request))
        if len(requests) == 1:
            return mock_response(500, json_body={"error": "boom"})
        if len(requests) == 2:
            return mock_response(429, json_body={"error": "slow down"})
        return mock_response(200, json_body={"ok": True})

    client = mount_mock(
        cloud_worker.build_worker_client("https://pantry.example.com", "tok"),
        handler,
    )
    page = ProcessedPage(
        page_number=1,
        page_count=1,
        markdown="# Soup\n",
        blocks=(OcrBlock(text="Soup", label="paragraph_title", order=1, box=(1, 2, 3, 4)),),
    )
    with client:
        result = cloud_worker.complete_job(
            client, "job-1", [page], retry_backoff=0.0
        )

    assert result == {"ok": True}
    assert len(requests) == 3


def test_complete_job_forwards_claim_token_only_when_present() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        bodies.append(request_json(request))
        return mock_response(200, json_body={"ok": True})

    client = mount_mock(
        cloud_worker.build_worker_client("https://pantry.example.com", "tok"),
        handler,
    )
    page = ProcessedPage(page_number=1, page_count=1, markdown="# Soup\n", blocks=())
    with client:
        cloud_worker.complete_job(client, "job-1", [page], claim_token="ct-123")
        cloud_worker.complete_job(client, "job-2", [page])

    assert bodies[0]["claim_token"] == "ct-123"
    assert "claim_token" not in bodies[1]


def test_process_job_encodes_display_jpeg_for_pdf_and_skips_for_jpeg(tmp_path: Any) -> None:
    pdf_path = tmp_path / "card.pdf"
    Image.new("RGB", (120, 80), (240, 220, 250)).save(pdf_path, "PDF")

    pages = cloud_worker.process_job(
        "card.pdf", pdf_path.read_bytes(), FakeOCR(), run_ocr.DEFAULT_MAX_NEW_TOKENS
    )
    assert len(pages) == 1
    assert pages[0].display_jpeg is not None
    assert pages[0].display_jpeg.startswith(b"\xff\xd8")

    jpg_pages = cloud_worker.process_job(
        "card.jpg", _jpeg_bytes(), FakeOCR(), run_ocr.DEFAULT_MAX_NEW_TOKENS
    )
    assert len(jpg_pages) == 1
    assert jpg_pages[0].display_jpeg is None


def test_process_job_scales_boxes_when_display_jpeg_is_downscaled(
    tmp_path: Any,
) -> None:
    pdf_path = tmp_path / "large.pdf"
    # Save a large PDF so rendered OCR image (3000px long edge) exceeds the
    # 1800px display JPEG cap.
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

    pages = cloud_worker.process_job(
        "large.pdf",
        pdf_path.read_bytes(),
        ScaledBoxOCR(),
        run_ocr.DEFAULT_MAX_NEW_TOKENS,
    )
    assert len(pages) == 1
    assert pages[0].display_jpeg is not None
    with Image.open(io.BytesIO(pages[0].display_jpeg)) as display_img:
        disp_w, disp_h = display_img.size
    assert max(disp_w, disp_h) == 1800
    assert pages[0].blocks[0].box == (0, 0, disp_w, disp_h)


@pytest.mark.parametrize(
    ("raw_name", "expected"),
    [
        ("", "upload.jpg"),
        (".", "upload.jpg"),
        ("..", "upload.jpg"),
        (".heic", "upload.heic"),
        ("..heic", "upload.heic"),
        ("../../etc/passwd", "passwd"),
        ("sub\\dir\\card.jpg", "card.jpg"),
        ("card.jpg", "card.jpg"),
    ],
)
def test_sanitize_filename_rejects_dots_and_traversal(
    raw_name: str, expected: str
) -> None:
    assert cloud_worker.sanitize_filename(raw_name) == expected


@pytest.mark.parametrize("filename", ["", ".", "..", "../../evil.jpg"])
def test_process_job_writes_sanitized_filename_inside_temp_dir(filename: str) -> None:
    pages = cloud_worker.process_job(
        filename, _jpeg_bytes(), FakeOCR(), run_ocr.DEFAULT_MAX_NEW_TOKENS
    )
    assert len(pages) == 1


def test_sanitize_error_message_strips_temp_paths_and_tracebacks() -> None:
    error = RuntimeError(
        "Traceback (most recent call last):\n"
        '  File "/tmp/janes-pantry-abc/worker.py", line 1, in <module>\n'
        "ValueError: cannot identify image file '/tmp/janes-pantry-abc/card.jpg'"
    )

    message = cloud_worker.sanitize_error_message(error)

    assert "/tmp" not in message
    assert "janes-pantry" not in message
    assert "Traceback" not in message
    assert "<upload>" in message


def test_main_once_returns_1_and_sanitizes_fail_message(monkeypatch: Any) -> None:
    _clear_worker_env(monkeypatch)
    ocr = FakeOCR()
    monkeypatch.setattr(cloud_worker.run_ocr, "build_ocr", lambda *, device: ocr)
    fail_payloads: list[dict[str, Any]] = []

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        path = request_path(request)
        if request.method == "POST" and path == "/api/worker/claim":
            return mock_response(
                200,
                json_body={"job": {"id": "job-1", "filename": "broken.jpg"}},
            )
        if request.method == "GET" and path == "/api/worker/jobs/job-1/source":
            return mock_response(200, content=b"not-an-image")
        if request.method == "POST" and path == "/api/worker/jobs/job-1/fail":
            fail_payloads.append(request_json(request))
            return mock_response(200, json_body={"ok": True})
        return mock_response(404)

    _install_mock_worker_client(monkeypatch, handler)
    result = cloud_worker.main(
        [
            "--url",
            "https://pantry.example.com",
            "--token",
            "tok",
            "--once",
        ]
    )

    assert result == 1
    assert len(fail_payloads) == 1
    message = fail_payloads[0]["error"]
    assert message
    assert "/tmp" not in message
    assert "janes-pantry" not in message
    assert "Traceback" not in message
    assert ocr.closed is True


def test_main_complete_400_does_not_double_fail(monkeypatch: Any) -> None:
    _clear_worker_env(monkeypatch)
    ocr = FakeOCR()
    monkeypatch.setattr(cloud_worker.run_ocr, "build_ocr", lambda *, device: ocr)
    fail_calls = 0
    complete_payload: dict[str, Any] = {}

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        nonlocal fail_calls
        path = request_path(request)
        if request.method == "POST" and path == "/api/worker/claim":
            return mock_response(
                200,
                json_body={
                    "job": {
                        "id": "job-1",
                        "filename": "card.jpg",
                        "claim_token": "claim-xyz",
                    }
                },
            )
        if request.method == "GET" and path == "/api/worker/jobs/job-1/source":
            return mock_response(200, content=_jpeg_bytes())
        if request.method == "POST" and path == "/api/worker/jobs/job-1/complete":
            complete_payload.update(request_json(request))
            return mock_response(
                400, json_body={"error": "OCR worker returned no pages."}
            )
        if request.method == "POST" and path == "/api/worker/jobs/job-1/fail":
            fail_calls += 1
            return mock_response(200, json_body={"ok": True})
        return mock_response(404)

    _install_mock_worker_client(monkeypatch, handler)
    result = cloud_worker.main(
        [
            "--url",
            "https://pantry.example.com",
            "--token",
            "tok",
            "--once",
        ]
    )

    assert result == 1
    assert fail_calls == 0
    assert complete_payload["claim_token"] == "claim-xyz"


def test_main_transient_download_failure_does_not_fail_job(
    monkeypatch: Any,
) -> None:
    _clear_worker_env(monkeypatch)
    ocr = FakeOCR()
    monkeypatch.setattr(cloud_worker.run_ocr, "build_ocr", lambda *, device: ocr)
    monkeypatch.setattr(
        cloud_worker, "_wait_for_retry", lambda delay, stop_event: None
    )
    source_calls = 0
    fail_calls = 0

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        nonlocal source_calls, fail_calls
        path = request_path(request)
        if request.method == "POST" and path == "/api/worker/claim":
            return mock_response(
                200,
                json_body={"job": {"id": "job-1", "filename": "card.jpg"}},
            )
        if request.method == "GET" and path == "/api/worker/jobs/job-1/source":
            source_calls += 1
            return mock_response(
                503, json_body={"error": "temporarily unavailable"}
            )
        if request.method == "POST" and path == "/api/worker/jobs/job-1/fail":
            fail_calls += 1
            return mock_response(200, json_body={"ok": True})
        return mock_response(404)

    _install_mock_worker_client(monkeypatch, handler)
    result = cloud_worker.main(
        [
            "--url",
            "https://pantry.example.com",
            "--token",
            "tok",
            "--once",
        ]
    )

    assert result == 1
    assert source_calls == 3
    assert fail_calls == 0


def test_main_claim_auth_error_fails_fast(monkeypatch: Any) -> None:
    _clear_worker_env(monkeypatch)
    ocr = FakeOCR()
    monkeypatch.setattr(cloud_worker.run_ocr, "build_ocr", lambda *, device: ocr)
    claim_calls = 0

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        nonlocal claim_calls
        claim_calls += 1
        return mock_response(401, json_body={"error": "Unauthorized"})

    _install_mock_worker_client(monkeypatch, handler)
    result = cloud_worker.main(
        [
            "--url",
            "https://pantry.example.com",
            "--token",
            "tok",
        ]
    )

    assert result == 1
    assert claim_calls == 1


def test_release_vram_calls_paddle_empty_cache_when_loaded(
    monkeypatch: Any,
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

    cloud_worker.release_vram()

    assert calls == ["empty_cache"]


def test_complete_job_serializes_blocks_and_display_image() -> None:
    sent_body: dict[str, Any] = {}

    def handler(request: niquests.PreparedRequest) -> niquests.Response:
        sent_body.update(request_json(request))
        return mock_response(200, json_body={"ok": True, "recipe_ids": ["r1"]})

    client = mount_mock(
        cloud_worker.build_worker_client("https://pantry.example.com", "tok"),
        handler,
    )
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
