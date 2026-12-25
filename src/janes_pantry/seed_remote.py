"""Batch-OCR local recipe files and seed them directly into the deployed D1/R2 backend."""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import (
    cloud_worker,
    collect_images,
    configure_logging,
    logger,
    run_ocr,
    validate_max_new_tokens,
)

_CONTENT_TYPES = {
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


def _cloudflare_request(
    url: str,
    token: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    content_type: str | None = None,
    timeout: float = 120,
) -> Any:
    headers = {"Authorization": f"Bearer {token}"}
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1500]
        raise RuntimeError(f"Cloudflare API {exc.code} for {url}: {detail}") from exc
    if not raw:
        return None
    return json.loads(raw.decode("utf-8"))


def _d1_batch(
    account_id: str,
    database_id: str,
    token: str,
    statements: list[dict[str, Any]],
) -> Any:
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{account_id}"
        f"/d1/database/{database_id}/query"
    )
    response = _cloudflare_request(
        url,
        token,
        method="POST",
        body=json.dumps({"batch": statements}).encode("utf-8"),
        content_type="application/json",
    )
    if isinstance(response, dict) and response.get("success") is False:
        raise RuntimeError(f"D1 query failed: {response.get('errors')}")
    return response


def _r2_put(
    account_id: str,
    bucket: str,
    key: str,
    data: bytes,
    content_type: str,
    token: str,
) -> None:
    encoded_key = urllib.parse.quote(key, safe="/")
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{account_id}"
        f"/r2/buckets/{urllib.parse.quote(bucket, safe='')}/objects/{encoded_key}"
    )
    response = _cloudflare_request(
        url,
        token,
        method="PUT",
        body=data,
        content_type=content_type,
    )
    if isinstance(response, dict) and response.get("success") is False:
        raise RuntimeError(f"R2 upload failed for {key}: {response.get('errors')}")


def _content_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in _CONTENT_TYPES:
        return _CONTENT_TYPES[suffix]
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def _safe_filename(filename: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in filename)


def _page_statements(
    *,
    recipe_id: str,
    source_filename: str,
    original_key: str,
    page: dict[str, Any],
    author: str = "Jane Moore",
) -> list[dict[str, Any]]:
    now = datetime.now(UTC).isoformat(timespec="seconds")
    statements: list[dict[str, Any]] = [
        {
            "sql": "DELETE FROM recipe_blocks WHERE recipe_id = ?",
            "params": [recipe_id],
        },
        {
            "sql": "DELETE FROM recipes WHERE id = ?",
            "params": [recipe_id],
        },
        {
            "sql": (
                "INSERT INTO recipes ("
                "id, title, author, source_filename, original_key, markdown, preview, "
                "source_page_number, source_page_count, created_at, updated_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            ),
            "params": [
                recipe_id,
                page["title"],
                author,
                source_filename,
                original_key,
                page.get("markdown", ""),
                page.get("preview", ""),
                page.get("page_number", 1),
                page.get("page_count", 1),
                now,
                now,
            ],
        },
    ]

    for block_index, block in enumerate(page.get("blocks", [])):
        statements.append(
            {
                "sql": (
                    "INSERT INTO recipe_blocks ("
                    "recipe_id, block_index, label, block_order, bbox_json, text"
                    ") VALUES (?, ?, ?, ?, ?, ?)"
                ),
                "params": [
                    recipe_id,
                    block_index,
                    block.get("label") or "",
                    block.get("order"),
                    json.dumps(block.get("box", [])),
                    block.get("text", ""),
                ],
            }
        )

    statements.extend(
        [
            {
                "sql": "DELETE FROM recipes_fts WHERE recipe_id = ?",
                "params": [recipe_id],
            },
            {
                "sql": (
                    "INSERT INTO recipes_fts (recipe_id, title, body) VALUES (?, ?, ?)"
                ),
                "params": [
                    recipe_id,
                    page["title"],
                    "\n".join(
                        str(block.get("text", "")) for block in page.get("blocks", [])
                    ),
                ],
            },
        ]
    )
    return statements


def seed_file(
    image_path: Path,
    ocr: Any,
    *,
    account_id: str,
    database_id: str,
    bucket: str,
    token: str,
    max_new_tokens: int,
    author: str = "Jane Moore",
) -> int:
    data = image_path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    object_key = f"originals/seed/{digest[:24]}/{_safe_filename(image_path.name)}"
    _r2_put(
        account_id,
        bucket,
        object_key,
        data,
        _content_type(image_path),
        token,
    )

    pages = cloud_worker.process_job(
        {"filename": image_path.name},
        data,
        ocr,
        max_new_tokens,
    )
    base_id = f"seed-{digest[:32]}"
    for page in pages:
        recipe_id = (
            base_id if len(pages) == 1 else f"{base_id}-p{page.get('page_number', 1)}"
        )
        _d1_batch(
            account_id,
            database_id,
            token,
            _page_statements(
                recipe_id=recipe_id,
                source_filename=image_path.name,
                original_key=object_key,
                page=page,
                author=author,
            ),
        )
        logger.info(
            "Seeded recipe %s from %s (page %s/%s)",
            recipe_id,
            image_path,
            page.get("page_number", 1),
            page.get("page_count", 1),
        )
    return len(pages)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Batch OCR local recipe files and seed them directly into the "
            "Cloudflare D1/R2 backend used by the website."
        )
    )
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Image/HEIC/PDF files or folders to seed",
    )
    parser.add_argument(
        "--account-id",
        default=os.environ.get("CLOUDFLARE_ACCOUNT_ID"),
        help="Cloudflare account ID (default: CLOUDFLARE_ACCOUNT_ID)",
    )
    parser.add_argument(
        "--database-id",
        default=os.environ.get("CLOUDFLARE_D1_DATABASE_ID"),
        help="D1 database ID (default: CLOUDFLARE_D1_DATABASE_ID)",
    )
    parser.add_argument(
        "--bucket",
        default=os.environ.get("CLOUDFLARE_R2_BUCKET", "janes-pantry-uploads"),
        help="R2 bucket name (default: CLOUDFLARE_R2_BUCKET or janes-pantry-uploads)",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("CLOUDFLARE_API_TOKEN"),
        help="Cloudflare API token (default: CLOUDFLARE_API_TOKEN)",
    )
    parser.add_argument(
        "--device",
        default="gpu:0",
        help="PaddleOCR-VL device (default: gpu:0)",
    )
    parser.add_argument(
        "--max-new-tokens",
        type=run_ocr._positive_int,
        default=run_ocr._DEFAULT_MAX_NEW_TOKENS,
        help="Maximum generated tokens per VLM call",
    )
    parser.add_argument(
        "--author",
        default="Jane Moore",
        help="Recipe author to record for seeded recipes (default: Jane Moore)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging()

    missing = [
        name
        for name, value in [
            ("account ID", args.account_id),
            ("D1 database ID", args.database_id),
            ("API token", args.token),
        ]
        if not value
    ]
    if missing:
        logger.error("Missing %s.", ", ".join(missing))
        return 2

    author = str(args.author).strip()
    if not author:
        logger.error("Author cannot be empty.")
        return 2

    try:
        max_new_tokens = validate_max_new_tokens(args.max_new_tokens)
        images = collect_images(args.paths)
    except (ValueError, FileNotFoundError) as exc:
        logger.error("Input validation failed: %s", exc)
        return 2

    logger.info(
        "Seeding %d file(s) into D1 database %s (bucket %s)",
        len(images),
        args.database_id,
        args.bucket,
    )

    failures = 0
    seeded_pages = 0
    ocr: Any | None = None
    try:
        for index, image_path in enumerate(images, start=1):
            logger.info("Seeding file %d/%d: %s", index, len(images), image_path)
            try:
                if ocr is None:
                    ocr = run_ocr.build_ocr(device=args.device)
                seeded_pages += seed_file(
                    image_path,
                    ocr,
                    account_id=args.account_id,
                    database_id=args.database_id,
                    bucket=args.bucket,
                    token=args.token,
                    max_new_tokens=max_new_tokens,
                    author=author,
                )
            except Exception as exc:  # noqa: BLE001 - keep seeding remaining files
                failures += 1
                logger.exception("Failed to seed %s: %s", image_path, exc)
    finally:
        if ocr is not None:
            ocr.close()

    logger.info(
        "Seed finished: %d file(s), %d recipe page(s), %d failure(s)",
        len(images),
        seeded_pages,
        failures,
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
