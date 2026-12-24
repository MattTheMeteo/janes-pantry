"""Poll the family website for upload jobs and process them on the local GPU."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from . import configure_logging, logger, open_prepared_pages, run_ocr


def _request(
    url: str,
    token: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 120,
) -> bytes:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    data: bytes | None = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _request_json(
    url: str,
    token: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
) -> Any:
    body = _request(url, token, method=method, payload=payload)
    if not body:
        return None
    return json.loads(body.decode("utf-8"))


def claim_job(base_url: str, token: str) -> dict[str, Any] | None:
    response = _request_json(
        f"{base_url}/api/worker/claim", token, method="POST", payload={}
    )
    if not isinstance(response, dict):
        return None
    job = response.get("job")
    return job if isinstance(job, dict) else None


def download_source(base_url: str, token: str, job_id: str) -> bytes:
    return _request(f"{base_url}/api/worker/jobs/{job_id}/source", token)


def complete_job(
    base_url: str, token: str, job_id: str, pages: list[dict[str, Any]]
) -> Any:
    return _request_json(
        f"{base_url}/api/worker/jobs/{job_id}/complete",
        token,
        method="POST",
        payload={"pages": pages},
    )


def fail_job(base_url: str, token: str, job_id: str, message: str) -> None:
    _request_json(
        f"{base_url}/api/worker/jobs/{job_id}/fail",
        token,
        method="POST",
        payload={"error": message[:4000]},
    )


def _truncate(text: str, limit: int) -> str:
    normalized = " ".join(text.split())
    return normalized if len(normalized) <= limit else f"{normalized[: limit - 1]}…"


def _title_from_lines(lines: list[dict[str, object]], fallback: str) -> str:
    for line in lines:
        if line.get("label") in {"paragraph_title", "doc_title"}:
            text = str(line.get("text", "")).strip()
            if text:
                return _truncate(text, 160)
    for line in lines:
        text = str(line.get("text", "")).strip()
        if text:
            return _truncate(text.split("\n")[0], 160)
    return _truncate(fallback, 160)


def _preview_from_lines(lines: list[dict[str, object]], title: str) -> str:
    texts = [
        str(line.get("text", "")).strip()
        for line in lines
        if str(line.get("text", "")).strip()
    ]
    filtered = [text for text in texts if text != title]
    return _truncate(" · ".join(filtered), 240)


def process_job(
    job: dict[str, Any],
    source_bytes: bytes,
    ocr: Any,
    max_new_tokens: int,
) -> list[dict[str, Any]]:
    filename = Path(str(job.get("filename") or "upload.jpg")).name
    with tempfile.TemporaryDirectory(prefix="janes-pantry-") as temp_dir:
        temp_path = Path(temp_dir)
        source_path = temp_path / filename
        source_path.write_bytes(source_bytes)
        output_dir = temp_path / "ocr"
        pages: list[dict[str, Any]] = []

        with open_prepared_pages(source_path, source_path.stem) as prepared_pages:
            for page in prepared_pages:
                lines = run_ocr._ocr_prepared_page(
                    page,
                    ocr,
                    output_dir=output_dir,
                    max_new_tokens=max_new_tokens,
                )
                markdown_path = output_dir / f"{page.output_prefix}.md"
                markdown = (
                    markdown_path.read_text(encoding="utf-8")
                    if markdown_path.exists()
                    else ""
                )
                title = _title_from_lines(lines, source_path.stem)
                pages.append(
                    {
                        "page_number": page.page_number,
                        "page_count": page.page_count,
                        "title": title,
                        "preview": _preview_from_lines(lines, title),
                        "markdown": markdown,
                        "blocks": lines,
                    }
                )

    return pages


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Poll the Jane's Pantry website and OCR uploaded files locally."
    )
    parser.add_argument(
        "--url",
        required=True,
        help="Base URL of the Jane's Pantry site (e.g. https://pantry.example.com)",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("WORKER_TOKEN"),
        help="Shared worker token (defaults to WORKER_TOKEN env var)",
    )
    parser.add_argument(
        "--device",
        default="gpu:0",
        help="PaddleOCR-VL device (default: gpu:0)",
    )
    parser.add_argument(
        "--max-new-tokens",
        type=int,
        default=4096,
        help="Maximum generated tokens per VLM call (default: 4096)",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=5.0,
        help="Seconds between idle polls (default: 5)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Claim and process at most one job, then exit",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging()

    if not args.token:
        logger.error("A worker token is required. Pass --token or set WORKER_TOKEN.")
        return 2

    base_url = args.url.rstrip("/")
    ocr: Any | None = None
    try:
        while True:
            try:
                job = claim_job(base_url, args.token)
            except Exception as exc:  # noqa: BLE001 - network/API errors are retryable
                logger.exception("Failed to claim a job from %s: %s", base_url, exc)
                if args.once:
                    return 1
                time.sleep(max(0.5, args.poll_interval))
                continue

            if job is None:
                logger.info("No queued jobs. Waiting…")
                if args.once:
                    return 0
                time.sleep(max(0.5, args.poll_interval))
                continue

            job_id = str(job.get("id", ""))
            filename = str(job.get("filename", "upload"))
            logger.info("Claimed job %s: %s", job_id, filename)
            try:
                source_bytes = download_source(base_url, args.token, job_id)
                if ocr is None:
                    ocr = run_ocr.build_ocr(device=args.device)
                pages = process_job(job, source_bytes, ocr, args.max_new_tokens)
                complete_job(base_url, args.token, job_id, pages)
                logger.info(
                    "Completed job %s: %d recipe page(s) saved to the website",
                    job_id,
                    len(pages),
                )
            except Exception as exc:  # noqa: BLE001 - report failed job and keep polling
                logger.exception("Job %s failed: %s", job_id, exc)
                try:
                    fail_job(base_url, args.token, job_id, str(exc))
                except Exception as report_exc:  # noqa: BLE001 - keep worker alive
                    logger.exception(
                        "Could not report failure for job %s: %s", job_id, report_exc
                    )

            if args.once:
                return 0
    finally:
        if ocr is not None:
            ocr.close()


if __name__ == "__main__":
    raise SystemExit(main())
