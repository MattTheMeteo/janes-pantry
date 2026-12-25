"""Poll the family website for upload jobs and process them on the local GPU."""

import argparse
import base64
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

from . import (
    ProcessedPage,
    configure_logging,
    encode_display_jpeg,
    logger,
    open_prepared_pages,
    positive_int,
    run_ocr,
)


def build_worker_client(
    base_url: str,
    token: str,
    *,
    cf_access_client_id: str | None = None,
    cf_access_client_secret: str | None = None,
    timeout: float = 120.0,
) -> httpx.Client:
    """Create a persistent HTTP client for polling the family website."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    if cf_access_client_id and cf_access_client_secret:
        headers["CF-Access-Client-Id"] = cf_access_client_id
        headers["CF-Access-Client-Secret"] = cf_access_client_secret
    return httpx.Client(
        base_url=base_url.rstrip("/"),
        headers=headers,
        timeout=timeout,
    )


def claim_job(client: httpx.Client) -> dict[str, Any] | None:
    response = client.post("/api/worker/claim", json={})
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        return None
    job = data.get("job")
    return job if isinstance(job, dict) else None


def download_source(client: httpx.Client, job_id: str) -> bytes:
    response = client.get(f"/api/worker/jobs/{job_id}/source")
    response.raise_for_status()
    return response.content


def _serialize_page(page: ProcessedPage) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "page_number": page.page_number,
        "page_count": page.page_count,
        "markdown": page.markdown,
        "blocks": [block.to_dict() for block in page.blocks],
    }
    if page.display_jpeg is not None:
        payload["display_image_base64"] = base64.b64encode(page.display_jpeg).decode(
            "ascii"
        )
    return payload


def complete_job(
    client: httpx.Client, job_id: str, pages: list[ProcessedPage]
) -> Any:
    response = client.post(
        f"/api/worker/jobs/{job_id}/complete",
        json={"pages": [_serialize_page(page) for page in pages]},
    )
    response.raise_for_status()
    return response.json() if response.content else None


def fail_job(client: httpx.Client, job_id: str, message: str) -> None:
    response = client.post(
        f"/api/worker/jobs/{job_id}/fail",
        json={"error": message[:4000]},
    )
    response.raise_for_status()


def process_job(
    filename: str,
    source_bytes: bytes,
    ocr: Any,
    max_new_tokens: int,
) -> list[ProcessedPage]:
    safe_name = Path(filename or "upload.jpg").name
    with tempfile.TemporaryDirectory(prefix="janes-pantry-") as temp_dir:
        source_path = Path(temp_dir) / safe_name
        source_path.write_bytes(source_bytes)
        pages: list[ProcessedPage] = []

        with open_prepared_pages(source_path, source_path.stem) as prepared_pages:
            for page in prepared_pages:
                blocks, markdown, _ = run_ocr.extract_page_ocr(
                    page,
                    ocr,
                    max_new_tokens=max_new_tokens,
                )
                pages.append(
                    ProcessedPage(
                        page_number=page.page_number,
                        page_count=page.page_count,
                        markdown=markdown,
                        blocks=tuple(blocks),
                        display_jpeg=encode_display_jpeg(page),
                    )
                )

    return pages


def next_backoff(current: float, *, base: float, maximum: float) -> float:
    """Grow idle/error sleep smoothly up to ``maximum`` seconds."""
    return min(maximum, max(base, current * 1.5))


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
        "--cf-access-client-id",
        default=os.environ.get("CF_ACCESS_CLIENT_ID"),
        help="Optional Cloudflare Access Service Token Client ID",
    )
    parser.add_argument(
        "--cf-access-client-secret",
        default=os.environ.get("CF_ACCESS_CLIENT_SECRET"),
        help="Optional Cloudflare Access Service Token Client Secret",
    )
    parser.add_argument(
        "--device",
        default="gpu:0",
        help="PaddleOCR-VL device (default: gpu:0)",
    )
    parser.add_argument(
        "--max-new-tokens",
        type=positive_int,
        default=run_ocr.DEFAULT_MAX_NEW_TOKENS,
        help=f"Maximum generated tokens per VLM call (default: {run_ocr.DEFAULT_MAX_NEW_TOKENS})",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=5.0,
        help="Initial seconds between idle polls (default: 5)",
    )
    parser.add_argument(
        "--max-poll-interval",
        type=float,
        default=60.0,
        help="Maximum backoff seconds between idle polls (default: 60)",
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

    base_sleep = max(0.5, args.poll_interval)
    max_sleep = max(base_sleep, args.max_poll_interval)
    sleep_seconds = base_sleep
    ocr: Any | None = None

    with build_worker_client(
        args.url,
        args.token,
        cf_access_client_id=args.cf_access_client_id,
        cf_access_client_secret=args.cf_access_client_secret,
    ) as client:
        try:
            while True:
                try:
                    job = claim_job(client)
                except Exception as exc:  # noqa: BLE001 - network/API errors are retryable
                    logger.exception(
                        "Failed to claim a job from %s: %s", args.url, exc
                    )
                    if args.once:
                        return 1
                    time.sleep(sleep_seconds)
                    sleep_seconds = next_backoff(
                        sleep_seconds, base=base_sleep, maximum=max_sleep
                    )
                    continue

                if job is None:
                    logger.info("No queued jobs. Waiting %.0fs…", sleep_seconds)
                    if args.once:
                        return 0
                    time.sleep(sleep_seconds)
                    sleep_seconds = next_backoff(
                        sleep_seconds, base=base_sleep, maximum=max_sleep
                    )
                    continue

                sleep_seconds = base_sleep
                job_id = str(job.get("id", ""))
                filename = str(job.get("filename", "upload"))
                logger.info("Claimed job %s: %s", job_id, filename)
                try:
                    source_bytes = download_source(client, job_id)
                    if ocr is None:
                        ocr = run_ocr.build_ocr(device=args.device)
                    pages = process_job(
                        filename, source_bytes, ocr, args.max_new_tokens
                    )
                    complete_job(client, job_id, pages)
                    logger.info(
                        "Completed job %s: %d recipe page(s) saved to the website",
                        job_id,
                        len(pages),
                    )
                except Exception as exc:  # noqa: BLE001 - report failed job and keep polling
                    logger.exception("Job %s failed: %s", job_id, exc)
                    try:
                        fail_job(client, job_id, str(exc))
                    except Exception as report_exc:  # noqa: BLE001 - keep worker alive
                        logger.exception(
                            "Could not report failure for job %s: %s",
                            job_id,
                            report_exc,
                        )

                if args.once:
                    return 0
        finally:
            if ocr is not None:
                ocr.close()


if __name__ == "__main__":
    raise SystemExit(main())
