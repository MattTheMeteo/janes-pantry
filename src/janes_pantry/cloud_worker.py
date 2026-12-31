"""Poll the family website for upload jobs and process them on the local GPU."""

import argparse
import base64
import gc
import io
import os
import re
import signal
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import niquests

from . import (
    ProcessedPage,
    configure_logging,
    encode_display_jpeg_with_size,
    logger,
    open_prepared_pages,
    positive_int,
    run_ocr,
    scale_blocks_to_size,
)

DEFAULT_RETRY_ATTEMPTS = 3
DEFAULT_RETRY_BACKOFF_SECONDS = 1.0
MAX_ERROR_MESSAGE_LENGTH = 4000
LOCAL_HTTP_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
_TEMP_PATH_RE = re.compile(
    r"(?:/tmp|/var/tmp|/private/var/folders|/var/folders)/[^\s'\")\]]+"
)
_TRANSPORT_ERRORS = (
    niquests.exceptions.ConnectionError,
    niquests.exceptions.Timeout,
    niquests.exceptions.ChunkedEncodingError,
    niquests.exceptions.ContentDecodingError,
)

class WorkerFatalError(Exception):
    """A configuration/server error that makes polling futile."""


class WorkerAuthError(WorkerFatalError):
    """Worker or Cloudflare Access authentication was rejected."""


class WorkerStoppedError(Exception):
    """Shutdown was requested while waiting to retry a transient error."""


def validate_worker_url(
    url: str, *, allow_insecure_http: bool = False
) -> str:
    """Reject plain HTTP for non-local hosts unless explicitly allowed."""
    parsed = urlsplit(url)
    if not parsed.scheme or not parsed.hostname:
        raise ValueError(
            f"Invalid worker URL {url!r}: expected an http(s) URL with a host."
        )
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(
            f"Unsupported worker URL scheme {parsed.scheme!r}: use https:// "
            "(or http:// for localhost)."
        )
    if parsed.scheme == "http" and not allow_insecure_http:
        host = parsed.hostname.lower()
        if host not in LOCAL_HTTP_HOSTS:
            raise ValueError(
                f"Refusing insecure http:// worker URL for host {host!r}; "
                "use https:// or pass --allow-insecure-http for local development."
            )
    return url


def _validate_cf_access_credentials(
    client_id: str | None, client_secret: str | None
) -> None:
    if bool(client_id) != bool(client_secret):
        raise ValueError(
            "CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET must be provided "
            "together (both or neither)."
        )


def build_worker_client(
    base_url: str,
    token: str,
    *,
    cf_access_client_id: str | None = None,
    cf_access_client_secret: str | None = None,
    timeout: float = 120.0,
) -> niquests.Session:
    """Create a persistent HTTP client for polling the family website."""
    _validate_cf_access_credentials(cf_access_client_id, cf_access_client_secret)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    if cf_access_client_id and cf_access_client_secret:
        headers["CF-Access-Client-Id"] = cf_access_client_id
        headers["CF-Access-Client-Secret"] = cf_access_client_secret
    return niquests.Session(
        base_url=base_url.rstrip("/"),
        headers=headers,
        timeout=timeout,
    )


def _auth_failure_message(client: niquests.Session, status: int) -> str:
    if status in _REDIRECT_STATUS_CODES:
        return (
            f"Claim request was redirected (HTTP {status}) to {client.base_url}. "
            "Cloudflare Access is likely blocking the worker; configure a "
            "Cloudflare Access service token (CF_ACCESS_CLIENT_ID and "
            "CF_ACCESS_CLIENT_SECRET) or run the worker under `op run`."
        )
    return (
        f"Worker authentication failed (HTTP {status}) calling {client.base_url}. "
        "Verify WORKER_TOKEN matches the server and, if Cloudflare Access "
        "protects the site, configure CF_ACCESS_CLIENT_ID and "
        "CF_ACCESS_CLIENT_SECRET."
    )


def claim_job(client: niquests.Session) -> dict[str, Any] | None:
    response = client.post("/api/worker/claim", json={}, allow_redirects=False)
    status = response.status_code
    if status is not None and (
        status in _REDIRECT_STATUS_CODES or status in {401, 403}
    ):
        message = _auth_failure_message(client, status)
        logger.error(message)
        raise WorkerAuthError(message)
    if status == 503:
        message = (
            f"Worker endpoint is unavailable (HTTP 503) at {client.base_url}; "
            "check the server configuration (such as WORKER_TOKEN) before retrying."
        )
        logger.error(message)
        raise WorkerFatalError(message)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        return None
    job = data.get("job")
    return job if isinstance(job, dict) else None


def _job_endpoint(job_id: str, action: str) -> str:
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError("Claimed job is missing a valid id.")
    return f"/api/worker/jobs/{quote(job_id, safe='')}/{action}"


def _is_retryable_status(status_code: int) -> bool:
    return status_code == 429 or 500 <= status_code < 600


def _is_cuda_oom(exc: BaseException) -> bool:
    message = f"{type(exc).__name__}: {exc}".lower()
    if "cudaerrormemoryallocation" in message or "cuda out of memory" in message:
        return True
    return "out of memory" in message and any(
        token in message for token in ("cuda", "gpu", "paddle")
    )


def is_transient_error(exc: BaseException) -> bool:
    """Return True for worker/network/CUDA errors that should not fail a job."""
    if isinstance(exc, _TRANSPORT_ERRORS):
        return True
    if isinstance(exc, niquests.HTTPError):
        status = exc.response.status_code if exc.response is not None else None
        return status is not None and _is_retryable_status(status)
    return _is_cuda_oom(exc)


def _wait_for_retry(
    delay: float, stop_event: threading.Event | None
) -> None:
    if stop_event is not None:
        if stop_event.wait(max(0.0, delay)):
            raise WorkerStoppedError("Shutdown requested while retrying.")
        return
    if delay > 0:
        time.sleep(delay)


def _retry_call[T](
    operation: Callable[[], T],
    *,
    description: str,
    max_attempts: int = DEFAULT_RETRY_ATTEMPTS,
    retry_backoff: float = DEFAULT_RETRY_BACKOFF_SECONDS,
    stop_event: threading.Event | None = None,
) -> T:
    attempts = max(1, max_attempts)
    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except Exception as exc:
            if not is_transient_error(exc) or attempt >= attempts:
                raise
            delay = max(0.0, retry_backoff) * (2 ** (attempt - 1))
            logger.warning(
                "Retrying %s after attempt %d/%d failed (%s); waiting %.1fs",
                description,
                attempt,
                attempts,
                exc,
                delay,
            )
            _wait_for_retry(delay, stop_event)
    raise AssertionError("unreachable")


def download_source_to_path(
    client: niquests.Session,
    job_id: str,
    destination: Path,
    *,
    max_attempts: int = DEFAULT_RETRY_ATTEMPTS,
    retry_backoff: float = DEFAULT_RETRY_BACKOFF_SECONDS,
    stop_event: threading.Event | None = None,
) -> Path:
    """Stream a job's source upload directly to ``destination``."""
    url = _job_endpoint(job_id, "source")

    def attempt() -> Path:
        with client.get(url, stream=True, allow_redirects=False) as response:
            response.raise_for_status()
            with destination.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=65536):
                    if isinstance(chunk, bytes) and chunk:
                        handle.write(chunk)
        return destination

    return _retry_call(
        attempt,
        description=f"download of job {job_id}",
        max_attempts=max_attempts,
        retry_backoff=retry_backoff,
        stop_event=stop_event,
    )


def download_source(
    client: niquests.Session,
    job_id: str,
    *,
    max_attempts: int = DEFAULT_RETRY_ATTEMPTS,
    retry_backoff: float = DEFAULT_RETRY_BACKOFF_SECONDS,
    stop_event: threading.Event | None = None,
) -> bytes:
    """Download a job's source upload into memory (backwards-compatible API)."""
    url = _job_endpoint(job_id, "source")
    buffer = io.BytesIO()

    def attempt() -> bytes:
        buffer.seek(0)
        buffer.truncate(0)
        with client.get(url, stream=True, allow_redirects=False) as response:
            response.raise_for_status()
            for chunk in response.iter_content(chunk_size=65536):
                if isinstance(chunk, bytes) and chunk:
                    buffer.write(chunk)
        return buffer.getvalue()

    return _retry_call(
        attempt,
        description=f"download of job {job_id}",
        max_attempts=max_attempts,
        retry_backoff=retry_backoff,
        stop_event=stop_event,
    )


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
    client: niquests.Session,
    job_id: str,
    pages: list[ProcessedPage],
    *,
    claim_token: str | None = None,
    max_attempts: int = DEFAULT_RETRY_ATTEMPTS,
    retry_backoff: float = DEFAULT_RETRY_BACKOFF_SECONDS,
    stop_event: threading.Event | None = None,
) -> Any:
    url = _job_endpoint(job_id, "complete")
    payload: dict[str, Any] = {
        "pages": [_serialize_page(page) for page in pages]
    }
    if claim_token is not None:
        payload["claim_token"] = claim_token

    def attempt() -> Any:
        response = client.post(url, json=payload, allow_redirects=False)
        response.raise_for_status()
        return response.json() if response.content else None

    return _retry_call(
        attempt,
        description=f"completion of job {job_id}",
        max_attempts=max_attempts,
        retry_backoff=retry_backoff,
        stop_event=stop_event,
    )


def fail_job(client: niquests.Session, job_id: str, message: str) -> None:
    response = client.post(
        _job_endpoint(job_id, "fail"),
        json={"error": message[:MAX_ERROR_MESSAGE_LENGTH]},
        allow_redirects=False,
    )
    response.raise_for_status()


def sanitize_filename(filename: str | None) -> str:
    """Return a safe basename for a temporary upload file."""
    raw = (filename or "").replace("\\", "/").strip()
    name = Path(raw).name.strip()
    if name in {"", ".", ".."}:
        return "upload.jpg"
    if name.startswith(".") and name.count(".") == 1:
        return f"upload{name}" if name.strip(".") else "upload.jpg"
    path = Path(name)
    if not path.stem or not path.stem.strip("."):
        suffix = path.suffix
        if suffix and suffix.strip("."):
            return f"upload{suffix}"
        return "upload.jpg"
    return name


def _source_path_for(temp_dir: Path, filename: str | None) -> Path:
    temp_root = temp_dir.resolve()
    source_path = temp_root / sanitize_filename(filename)
    if source_path.resolve().parent != temp_root:
        raise ValueError("Refusing to write an upload outside the temporary directory.")
    return source_path


def _process_source_file(
    source_path: Path, ocr: Any, max_new_tokens: int
) -> list[ProcessedPage]:
    pages: list[ProcessedPage] = []
    with open_prepared_pages(source_path, source_path.stem) as prepared_pages:
        for page in prepared_pages:
            blocks, markdown, _ = run_ocr.extract_page_ocr(
                page,
                ocr,
                max_new_tokens=max_new_tokens,
            )
            encoded_display = encode_display_jpeg_with_size(page)
            if encoded_display is not None:
                display_jpeg, source_size, display_size = encoded_display
                scaled_blocks = scale_blocks_to_size(
                    blocks, source_size, display_size
                )
            else:
                display_jpeg = None
                scaled_blocks = tuple(blocks)
            pages.append(
                ProcessedPage(
                    page_number=page.page_number,
                    page_count=page.page_count,
                    markdown=markdown,
                    blocks=scaled_blocks,
                    display_jpeg=display_jpeg,
                )
            )
    return pages


def process_job(
    filename: str,
    source_bytes: bytes,
    ocr: Any,
    max_new_tokens: int,
) -> list[ProcessedPage]:
    with tempfile.TemporaryDirectory(prefix="janes-pantry-") as temp_dir:
        source_path = _source_path_for(Path(temp_dir), filename)
        source_path.write_bytes(source_bytes)
        return _process_source_file(source_path, ocr, max_new_tokens)


def sanitize_error_message(error: BaseException | str) -> str:
    """Return a concise, user-visible error without temp paths or tracebacks."""
    if isinstance(error, BaseException):
        message = str(error).strip() or type(error).__name__
    else:
        message = error.strip()
    if "Traceback (most recent call last)" in message:
        message = message.rsplit("\n", 1)[-1].strip()
    message = _TEMP_PATH_RE.sub("<upload>", message)
    message = re.sub(r"/tmp/[^\s'\")\]]+", "<upload>", message)
    message = " ".join(message.split())
    if not message:
        return "OCR worker failed."
    return message[:MAX_ERROR_MESSAGE_LENGTH]


def release_vram() -> None:
    """Collect Python garbage and clear Paddle's CUDA cache when in use."""
    gc.collect()
    paddle_module = sys.modules.get("paddle")
    if paddle_module is None:
        return
    try:
        cuda = getattr(
            getattr(paddle_module, "device", None),
            "cuda",
            None,
        )
        if cuda is None:
            return
        device_count = getattr(cuda, "device_count", None)
        if callable(device_count) and device_count() <= 0:
            return
        empty_cache = getattr(cuda, "empty_cache", None)
        if callable(empty_cache):
            empty_cache()
    except Exception:  # noqa: BLE001 - best-effort cleanup should never crash worker
        logger.debug("Could not clear CUDA VRAM cache", exc_info=True)


def next_backoff(current: float, *, base: float, maximum: float) -> float:
    """Grow idle/error sleep smoothly up to ``maximum`` seconds."""
    return min(maximum, max(base, current * 1.5))


def _flag_provided(argv: list[str], flag: str) -> bool:
    return any(arg == flag or arg.startswith(f"{flag}=") for arg in argv)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        description="Poll the Jane's Pantry website and OCR uploaded files locally."
    )
    parser.add_argument(
        "--url",
        required=True,
        help="Base URL of the Jane's Pantry site (e.g. https://pantry.example.com)",
    )
    parser.add_argument(
        "--allow-insecure-http",
        action="store_true",
        help="Allow http:// for non-local hosts (local development only)",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Shared worker token (defaults to WORKER_TOKEN env var)",
    )
    parser.add_argument(
        "--cf-access-client-id",
        default=None,
        help="Optional Cloudflare Access Service Token Client ID",
    )
    parser.add_argument(
        "--cf-access-client-secret",
        default=None,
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
    args = parser.parse_args(raw_argv)
    if args.token is None:
        args.token = os.environ.get("WORKER_TOKEN")
    if args.cf_access_client_id is None:
        args.cf_access_client_id = os.environ.get("CF_ACCESS_CLIENT_ID")
    if args.cf_access_client_secret is None:
        args.cf_access_client_secret = os.environ.get("CF_ACCESS_CLIENT_SECRET")
    args.cli_secrets = [
        flag
        for flag in ("--token", "--cf-access-client-secret")
        if _flag_provided(raw_argv, flag)
    ]
    return args


def _install_signal_handlers(
    stop_event: threading.Event,
) -> list[tuple[int, Any]]:
    previous: list[tuple[int, Any]] = []

    def handler(signum: int, _frame: Any) -> None:
        logger.info(
            "Received signal %s; finishing current job and shutting down…",
            signum,
        )
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            previous.append((int(sig), signal.getsignal(sig)))
            signal.signal(sig, handler)
        except (OSError, ValueError):
            logger.debug("Could not install signal handler for %s", sig)
    return previous


def _restore_signal_handlers(previous: list[tuple[int, Any]]) -> None:
    for sig, handler in previous:
        try:
            signal.signal(sig, handler)
        except (OSError, ValueError):
            pass


def _run_worker_loop(
    client: niquests.Session,
    ocr: Any,
    args: argparse.Namespace,
    stop_event: threading.Event,
) -> int:
    base_sleep = max(0.5, args.poll_interval)
    max_sleep = max(base_sleep, args.max_poll_interval)
    sleep_seconds = base_sleep

    while not stop_event.is_set():
        try:
            job = claim_job(client)
        except WorkerFatalError as exc:
            logger.error("Worker cannot continue: %s", exc)
            return 1
        except Exception as exc:  # noqa: BLE001 - network/API errors are retryable
            logger.exception("Failed to claim a job from %s: %s", args.url, exc)
            if args.once:
                return 1
            if stop_event.wait(sleep_seconds):
                break
            sleep_seconds = next_backoff(
                sleep_seconds, base=base_sleep, maximum=max_sleep
            )
            continue

        if job is None:
            logger.info("No queued jobs. Waiting %.0fs…", sleep_seconds)
            if args.once:
                return 0
            if stop_event.wait(sleep_seconds):
                break
            sleep_seconds = next_backoff(
                sleep_seconds, base=base_sleep, maximum=max_sleep
            )
            continue

        sleep_seconds = base_sleep
        raw_job_id = job.get("id", "")
        job_id = str(raw_job_id) if raw_job_id is not None else ""
        filename = str(job.get("filename") or "upload")
        raw_claim_token = job.get("claim_token")
        claim_token = (
            str(raw_claim_token) if raw_claim_token is not None else None
        )
        logger.info("Claimed job %s: %s", job_id or "<missing>", filename)
        if not job_id.strip():
            logger.error(
                "Claimed job is missing an id; skipping without reporting failure."
            )
            release_vram()
            if args.once:
                return 1
            if stop_event.wait(sleep_seconds):
                break
            continue

        job_succeeded = False
        try:
            with tempfile.TemporaryDirectory(prefix="janes-pantry-") as temp_dir:
                source_path = _source_path_for(Path(temp_dir), filename)
                download_source_to_path(
                    client,
                    job_id,
                    source_path,
                    stop_event=stop_event,
                )
                pages = _process_source_file(
                    source_path,
                    ocr,
                    args.max_new_tokens,
                )
            try:
                complete_job(
                    client,
                    job_id,
                    pages,
                    claim_token=claim_token,
                    stop_event=stop_event,
                )
            except niquests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else None
                if status is not None and 400 <= status < 500:
                    logger.error(
                        "Server rejected completion of job %s with HTTP %d; "
                        "treating the job as handled without calling the fail endpoint: %s",
                        job_id,
                        status,
                        exc,
                    )
                else:
                    raise
            else:
                logger.info(
                    "Completed job %s: %d recipe page(s) saved to the website",
                    job_id,
                    len(pages),
                )
                job_succeeded = True
        except WorkerStoppedError:
            logger.info(
                "Shutdown requested while processing job %s; leaving it for retry.",
                job_id,
            )
        except Exception as exc:  # noqa: BLE001 - keep polling after job errors
            if is_transient_error(exc):
                logger.exception(
                    "Transient worker error processing job %s; leaving job for retry: %s",
                    job_id,
                    exc,
                )
            elif (
                isinstance(exc, niquests.HTTPError)
                and exc.response is not None
                and exc.response.status_code in {401, 403}
            ):
                logger.error(
                    "Authentication failed while processing job %s (HTTP %d); "
                    "not failing job: %s",
                    job_id,
                    exc.response.status_code,
                    exc,
                )
            else:
                logger.exception("Job %s failed: %s", job_id, exc)
                try:
                    fail_job(client, job_id, sanitize_error_message(exc))
                except Exception as report_exc:  # noqa: BLE001 - keep worker alive
                    logger.exception(
                        "Could not report failure for job %s: %s",
                        job_id,
                        report_exc,
                    )
        finally:
            release_vram()

        if args.once:
            return 0 if job_succeeded else 1
        if stop_event.is_set():
            break

    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging()

    if not args.token:
        logger.error("A worker token is required. Pass --token or set WORKER_TOKEN.")
        return 2

    try:
        _validate_cf_access_credentials(
            args.cf_access_client_id, args.cf_access_client_secret
        )
    except ValueError as exc:
        logger.error("%s", exc)
        return 2

    try:
        validate_worker_url(
            args.url, allow_insecure_http=bool(args.allow_insecure_http)
        )
    except ValueError as exc:
        logger.error("%s", exc)
        return 2

    for flag in getattr(args, "cli_secrets", []):
        logger.warning(
            "Secret passed via %s on the command line; prefer environment "
            "variables or `op run` so it is not exposed in process listings.",
            flag,
        )

    stop_event = threading.Event()
    previous_handlers = _install_signal_handlers(stop_event)
    try:
        try:
            ocr = run_ocr.build_ocr(device=args.device)
        except Exception as exc:  # noqa: BLE001 - fail fast before claiming jobs
            logger.exception(
                "Failed to initialize OCR pipeline (device=%s); refusing to "
                "claim jobs: %s",
                args.device,
                exc,
            )
            return 1

        try:
            with build_worker_client(
                args.url,
                args.token,
                cf_access_client_id=args.cf_access_client_id,
                cf_access_client_secret=args.cf_access_client_secret,
            ) as client:
                return _run_worker_loop(client, ocr, args, stop_event)
        finally:
            ocr.close()
    finally:
        _restore_signal_handlers(previous_handlers)


if __name__ == "__main__":
    raise SystemExit(main())
