"""Batch-OCR local recipe files and seed them directly into the deployed D1/R2 backend."""

import argparse
import hashlib
import json
import mimetypes
import os
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from . import (
    OcrBlock,
    ProcessedPage,
    cloud_worker,
    collect_images,
    configure_logging,
    logger,
    positive_int,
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


def build_cloudflare_client(token: str, *, timeout: float = 120.0) -> httpx.Client:
    return httpx.Client(
        base_url="https://api.cloudflare.com/client/v4",
        headers={"Authorization": f"Bearer {token}"},
        timeout=timeout,
    )


def _cloudflare_request(
    client: httpx.Client,
    path: str,
    *,
    method: str = "GET",
    content: bytes | None = None,
    json_body: Any = None,
    content_type: str | None = None,
) -> Any:
    headers = {"Content-Type": content_type} if content_type else None
    response = client.request(
        method,
        path,
        content=content,
        json=json_body,
        headers=headers,
    )
    if response.is_error:
        detail = response.text[:1500]
        raise RuntimeError(
            f"Cloudflare API {response.status_code} for {path}: {detail}"
        )
    if not response.content:
        return None
    return response.json()


def _d1_batch(
    client: httpx.Client,
    account_id: str,
    database_id: str,
    statements: list[dict[str, Any]],
) -> Any:
    path = f"/accounts/{account_id}/d1/database/{database_id}/query"
    response = _cloudflare_request(
        client,
        path,
        method="POST",
        json_body={"batch": statements},
    )
    if isinstance(response, dict) and response.get("success") is False:
        raise RuntimeError(f"D1 query failed: {response.get('errors')}")
    return response


def fetch_existing_seed_ids(
    client: httpx.Client, account_id: str, database_id: str
) -> set[str]:
    """Return existing ``seed-*`` recipe IDs currently stored in D1."""
    path = f"/accounts/{account_id}/d1/database/{database_id}/query"
    response = _cloudflare_request(
        client,
        path,
        method="POST",
        json_body={"sql": "SELECT id FROM recipes WHERE id LIKE 'seed-%'"},
    )
    if not isinstance(response, dict):
        return set()
    if response.get("success") is False:
        raise RuntimeError(f"D1 query failed: {response.get('errors')}")
    result_sets = response.get("result") or []
    ids: set[str] = set()
    for result_set in result_sets:
        for row in result_set.get("results", []):
            recipe_id = row.get("id")
            if isinstance(recipe_id, str):
                ids.add(recipe_id)
    return ids


def _r2_put(
    client: httpx.Client,
    account_id: str,
    bucket: str,
    key: str,
    data: bytes,
    content_type: str,
) -> None:
    encoded_key = urllib.parse.quote(key, safe="/")
    path = (
        f"/accounts/{account_id}"
        f"/r2/buckets/{urllib.parse.quote(bucket, safe='')}/objects/{encoded_key}"
    )
    response = _cloudflare_request(
        client,
        path,
        method="PUT",
        content=data,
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


def _truncate(text: str, limit: int) -> str:
    normalized = " ".join(text.split())
    return normalized if len(normalized) <= limit else f"{normalized[: limit - 1]}…"


def _title_from_blocks(blocks: tuple[OcrBlock, ...], fallback: str) -> str:
    for block in blocks:
        if block.label in {"paragraph_title", "doc_title"} and block.text.strip():
            return _truncate(block.text.strip(), 160)
    for block in blocks:
        if block.text.strip():
            return _truncate(block.text.strip().split("\n")[0], 160)
    return _truncate(fallback, 160)


def _preview_from_blocks(blocks: tuple[OcrBlock, ...], title: str) -> str:
    texts = [
        block.text.strip()
        for block in blocks
        if block.text.strip() and block.text.strip() != title
    ]
    return _truncate(" · ".join(texts), 240)


def _page_statements(
    *,
    recipe_id: str,
    source_filename: str,
    original_key: str,
    display_key: str,
    page: ProcessedPage,
    author: str = "Jane Moore",
) -> list[dict[str, Any]]:
    now = datetime.now(UTC).isoformat(timespec="seconds")
    title = _title_from_blocks(page.blocks, Path(source_filename).stem)
    preview = _preview_from_blocks(page.blocks, title)

    # Upsert via ON CONFLICT instead of DELETE + INSERT so family edits and
    # comments (which ON DELETE CASCADE from recipes) are preserved on re-seed.
    statements: list[dict[str, Any]] = [
        {
            "sql": (
                "INSERT INTO recipes ("
                "id, title, author, source_filename, original_key, display_key, "
                "markdown, preview, source_page_number, source_page_count, "
                "created_at, updated_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "title = excluded.title, "
                "author = excluded.author, "
                "source_filename = excluded.source_filename, "
                "original_key = excluded.original_key, "
                "display_key = excluded.display_key, "
                "markdown = excluded.markdown, "
                "preview = excluded.preview, "
                "source_page_number = excluded.source_page_number, "
                "source_page_count = excluded.source_page_count, "
                "updated_at = excluded.updated_at"
            ),
            "params": [
                recipe_id,
                title,
                author,
                source_filename,
                original_key,
                display_key,
                page.markdown,
                preview,
                page.page_number,
                page.page_count,
                now,
                now,
            ],
        },
        {
            "sql": "DELETE FROM recipe_blocks WHERE recipe_id = ?",
            "params": [recipe_id],
        },
    ]

    for block_index, block in enumerate(page.blocks):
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
                    block.label,
                    block.order,
                    json.dumps(list(block.box)),
                    block.text,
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
                    title,
                    "\n".join(block.text for block in page.blocks),
                ],
            },
        ]
    )
    return statements


def seed_file(
    client: httpx.Client,
    image_path: Path,
    ocr: Any,
    *,
    account_id: str,
    database_id: str,
    bucket: str,
    max_new_tokens: int,
    author: str = "Jane Moore",
    existing_ids: set[str] | None = None,
) -> int:
    data = image_path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    base_id = f"seed-{digest[:32]}"

    if existing_ids is not None and (
        base_id in existing_ids or f"{base_id}-p1" in existing_ids
    ):
        logger.info("Skipping already-seeded file %s (%s)", image_path, base_id)
        return 0

    object_key = f"originals/seed/{digest[:24]}/{_safe_filename(image_path.name)}"
    _r2_put(
        client,
        account_id,
        bucket,
        object_key,
        data,
        _content_type(image_path),
    )

    pages = cloud_worker.process_job(
        image_path.name,
        data,
        ocr,
        max_new_tokens,
    )
    for page in pages:
        recipe_id = (
            base_id if len(pages) == 1 else f"{base_id}-p{page.page_number}"
        )
        display_key = ""
        if page.display_jpeg is not None:
            display_key = (
                f"display/seed/{digest[:24]}/"
                f"{_safe_filename(image_path.stem)}_p{page.page_number}.jpg"
            )
            _r2_put(
                client,
                account_id,
                bucket,
                display_key,
                page.display_jpeg,
                "image/jpeg",
            )

        _d1_batch(
            client,
            account_id,
            database_id,
            _page_statements(
                recipe_id=recipe_id,
                source_filename=image_path.name,
                original_key=object_key,
                display_key=display_key,
                page=page,
                author=author,
            ),
        )
        logger.info(
            "Seeded recipe %s from %s (page %s/%s)",
            recipe_id,
            image_path,
            page.page_number,
            page.page_count,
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
        type=positive_int,
        default=run_ocr.DEFAULT_MAX_NEW_TOKENS,
        help="Maximum generated tokens per VLM call",
    )
    parser.add_argument(
        "--author",
        default="Jane Moore",
        help="Recipe author to record for seeded recipes (default: Jane Moore)",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip files whose deterministic seed ID already exists in D1",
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
    with build_cloudflare_client(args.token) as client:
        existing_ids: set[str] | None = None
        if args.skip_existing:
            try:
                existing_ids = fetch_existing_seed_ids(
                    client, args.account_id, args.database_id
                )
                logger.info(
                    "Found %d existing seeded recipe(s) in D1", len(existing_ids)
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Failed to query existing seed IDs: %s", exc)
                return 1

        try:
            for index, image_path in enumerate(images, start=1):
                logger.info("Seeding file %d/%d: %s", index, len(images), image_path)
                try:
                    if ocr is None:
                        ocr = run_ocr.build_ocr(device=args.device)
                    seeded_pages += seed_file(
                        client,
                        image_path,
                        ocr,
                        account_id=args.account_id,
                        database_id=args.database_id,
                        bucket=args.bucket,
                        max_new_tokens=max_new_tokens,
                        author=author,
                        existing_ids=existing_ids,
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
