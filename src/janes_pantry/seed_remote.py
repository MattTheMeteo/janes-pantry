"""Batch-OCR local recipe files and seed them directly into the deployed D1/R2 backend."""

import argparse
import hashlib
import json
import mimetypes
import os
import time
import urllib.parse
from collections.abc import Mapping, MutableMapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import niquests

from . import (
    OcrBlock,
    ProcessedPage,
    collect_images,
    configure_logging,
    logger,
    positive_int,
    recipe_structurer,
    run_ocr,
    validate_max_new_tokens,
)

_CONTENT_TYPES = {
    ".bmp": "image/bmp",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".webp": "image/webp",
}

_RETRY_ATTEMPTS = 3
_RETRY_BASE_DELAY = 0.5
_TRANSPORT_ERRORS = (
    niquests.exceptions.ConnectionError,
    niquests.exceptions.Timeout,
    niquests.exceptions.ChunkedEncodingError,
    niquests.exceptions.ContentDecodingError,
)
VALID_BOXES = ("brown", "green")
MAX_MEAL_TYPE_LENGTH = 80


def normalize_box(value: str | None) -> str:
    """Validate and normalize an optional recipe box ('brown', 'green', or '')."""
    normalized = (value or "").strip().lower()
    if normalized not in {"", *VALID_BOXES}:
        allowed = ", ".join(VALID_BOXES)
        raise ValueError(f"Invalid box {value!r}; expected one of: {allowed}.")
    return normalized


def normalize_meal_type(value: str | None) -> str:
    """Validate and normalize an optional meal type."""
    normalized = (value or "").strip()
    if len(normalized) > MAX_MEAL_TYPE_LENGTH:
        raise ValueError(
            f"Meal type must be {MAX_MEAL_TYPE_LENGTH} characters or fewer."
        )
    return normalized


def build_cloudflare_client(
    token: str, *, timeout: float = 120.0
) -> niquests.Session:
    return niquests.Session(
        base_url="https://api.cloudflare.com/client/v4",
        headers={"Authorization": f"Bearer {token}"},
        timeout=timeout,
    )


def _cloudflare_request(
    client: niquests.Session,
    path: str,
    *,
    method: str = "GET",
    content: bytes | None = None,
    json_body: Any = None,
    content_type: str | None = None,
) -> Any:
    headers = {"Content-Type": content_type} if content_type else None
    response: niquests.Response | None = None
    for attempt in range(_RETRY_ATTEMPTS):
        try:
            response = client.request(
                method,
                path,
                data=content,
                json=json_body,
                headers=headers,
                allow_redirects=False,
            )
        except _TRANSPORT_ERRORS:
            if attempt + 1 >= _RETRY_ATTEMPTS:
                raise
            time.sleep(_RETRY_BASE_DELAY * (2**attempt))
            continue

        status_code = response.status_code
        retryable_status = status_code == 429 or (
            status_code is not None and 500 <= status_code < 600
        )
        if retryable_status and attempt + 1 < _RETRY_ATTEMPTS:
            time.sleep(_RETRY_BASE_DELAY * (2**attempt))
            continue
        break

    if response is None:
        raise RuntimeError(f"Cloudflare API request failed for {path}")
    if not response.ok:
        detail = (response.text or "")[:1500]
        raise RuntimeError(
            f"Cloudflare API {response.status_code} for {path}: {detail}"
        )
    if not response.content:
        return None
    return response.json()


def _d1_query_path(account_id: str, database_id: str) -> str:
    account = urllib.parse.quote(account_id, safe="")
    database = urllib.parse.quote(database_id, safe="")
    return f"/accounts/{account}/d1/database/{database}/query"


def _d1_query_rows(
    client: niquests.Session,
    account_id: str,
    database_id: str,
    sql: str,
    params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    body: dict[str, Any] = {"sql": sql}
    if params:
        body["params"] = params
    response = _cloudflare_request(
        client,
        _d1_query_path(account_id, database_id),
        method="POST",
        json_body=body,
    )
    if isinstance(response, dict) and response.get("success") is False:
        raise RuntimeError(f"D1 query failed: {response.get('errors')}")
    if not isinstance(response, dict):
        return []
    rows: list[dict[str, Any]] = []
    for result_set in response.get("result") or []:
        for row in result_set.get("results", []):
            if isinstance(row, dict):
                rows.append(row)
    return rows


def _d1_batch(
    client: niquests.Session,
    account_id: str,
    database_id: str,
    statements: list[dict[str, Any]],
) -> Any:
    response = _cloudflare_request(
        client,
        _d1_query_path(account_id, database_id),
        method="POST",
        json_body={"batch": statements},
    )
    if isinstance(response, dict) and response.get("success") is False:
        raise RuntimeError(f"D1 query failed: {response.get('errors')}")
    return response


def fetch_existing_seed_ids(
    client: niquests.Session, account_id: str, database_id: str
) -> dict[str, int]:
    """Return existing ``seed-*`` recipe IDs mapped to their source page counts."""
    rows = _d1_query_rows(
        client,
        account_id,
        database_id,
        "SELECT id, source_page_count FROM recipes WHERE id LIKE 'seed-%'",
    )
    existing: dict[str, int] = {}
    for row in rows:
        recipe_id = row.get("id")
        if not isinstance(recipe_id, str):
            continue
        raw_count = row.get("source_page_count", 1)
        try:
            page_count = int(raw_count)
        except (TypeError, ValueError):
            page_count = 1
        existing[recipe_id] = max(page_count, 1)
    return existing


def fetch_edited_recipe_ids(
    client: niquests.Session, account_id: str, database_id: str
) -> set[str]:
    """Return recipe IDs that have at least one human edit recorded in D1."""
    rows = _d1_query_rows(
        client,
        account_id,
        database_id,
        "SELECT DISTINCT recipe_id FROM recipe_edits",
    )
    edited: set[str] = set()
    for row in rows:
        recipe_id = row.get("recipe_id")
        if isinstance(recipe_id, str):
            edited.add(recipe_id)
    return edited


def _r2_put(
    client: niquests.Session,
    account_id: str,
    bucket: str,
    key: str,
    data: bytes,
    content_type: str,
) -> None:
    encoded_key = urllib.parse.quote(key, safe="/")
    account = urllib.parse.quote(account_id, safe="")
    encoded_bucket = urllib.parse.quote(bucket, safe="")
    path = f"/accounts/{account}/r2/buckets/{encoded_bucket}/objects/{encoded_key}"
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


_IGNORED_TITLE_LABELS = frozenset(
    {"number", "footer", "header_image", "footer_image"}
)
_PREVIEW_SECTION_HEADINGS = frozenset(
    {"ingredients", "directions", "instructions", "method"}
)


def _title_from_blocks(blocks: tuple[OcrBlock, ...], fallback: str) -> str:
    for preferred in ({"paragraph_title", "doc_title"}, {"header"}):
        for block in blocks:
            if block.label in preferred:
                cleaned = recipe_structurer.strip_html(block.text).strip()
                if cleaned:
                    return _truncate(cleaned, 160)
    for block in blocks:
        if block.label in _IGNORED_TITLE_LABELS:
            continue
        cleaned = recipe_structurer.strip_html(block.text).strip()
        if cleaned:
            first_line = next(
                (line.strip() for line in cleaned.splitlines() if line.strip()),
                "",
            )
            if first_line:
                return _truncate(first_line, 160)
    return _truncate(fallback, 160)


def _preview_from_blocks(blocks: tuple[OcrBlock, ...], title: str) -> str:
    title_lower = title.strip().lower()
    texts: list[str] = []
    for block in blocks:
        if block.label in _IGNORED_TITLE_LABELS or block.label == "header":
            continue
        cleaned = " ".join(recipe_structurer.strip_html(block.text).split())
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if lowered == title_lower or lowered in _PREVIEW_SECTION_HEADINGS:
            continue
        texts.append(cleaned)
    return _truncate(" · ".join(texts), 240)


def _utc_timestamp() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _page_statements(
    *,
    recipe_id: str,
    source_filename: str,
    original_key: str,
    display_key: str,
    page: ProcessedPage,
    author: str = "Jane Moore",
    meal_type: str = "",
    box: str = "",
) -> list[dict[str, Any]]:
    now = _utc_timestamp()
    title = (
        _truncate(page.title.strip(), 160)
        if page.title and page.title.strip()
        else _title_from_blocks(page.blocks, Path(source_filename).stem)
    )
    preview = _preview_from_blocks(page.blocks, title)
    normalized_meal_type = normalize_meal_type(meal_type)
    normalized_box = normalize_box(box)

    # Upsert via ON CONFLICT instead of DELETE + INSERT so family edits and
    # comments (which ON DELETE CASCADE from recipes) are preserved on re-seed.
    statements: list[dict[str, Any]] = [
        {
            "sql": (
                "INSERT INTO recipes ("
                "id, title, author, meal_type, box, source_filename, original_key, "
                "display_key, markdown, preview, source_page_number, source_page_count, "
                "created_at, updated_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "title = excluded.title, "
                "author = excluded.author, "
                "meal_type = excluded.meal_type, "
                "box = excluded.box, "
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
                normalized_meal_type,
                normalized_box,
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


def _normalize_existing_seeds(
    existing_ids: Mapping[str, int] | set[str] | None,
) -> dict[str, int] | None:
    if existing_ids is None:
        return None
    if isinstance(existing_ids, Mapping):
        normalized: dict[str, int] = {}
        for recipe_id, raw_count in existing_ids.items():
            try:
                page_count = int(raw_count)
            except (TypeError, ValueError):
                page_count = 1
            normalized[str(recipe_id)] = max(page_count, 1)
        return normalized
    return {str(recipe_id): 0 for recipe_id in existing_ids}


def _expected_recipe_ids(base_id: str, existing: Mapping[str, int]) -> set[str]:
    if base_id in existing:
        page_count = existing[base_id]
        if page_count <= 1:
            return {base_id}
        return {f"{base_id}-p{index}" for index in range(1, page_count + 1)}

    prefix = f"{base_id}-p"
    suffixed = {
        recipe_id: page_count
        for recipe_id, page_count in existing.items()
        if recipe_id.startswith(prefix) and recipe_id[len(prefix) :].isdigit()
    }
    if not suffixed:
        return set()
    page_counts = [count for count in suffixed.values() if count > 0]
    if page_counts:
        expected_count = max(page_counts)
        return {f"{base_id}-p{index}" for index in range(1, expected_count + 1)}
    return set(suffixed)


def _skip_decision(
    base_id: str,
    existing: Mapping[str, int],
    edited_ids: set[str] | None,
    *,
    overwrite_existing: bool,
    force_overwrite_edited: bool,
) -> tuple[str, list[str]] | None:
    expected_ids = _expected_recipe_ids(base_id, existing)
    if not expected_ids:
        return None
    complete = expected_ids <= existing.keys()
    if not overwrite_existing:
        return ("seeded", [base_id]) if complete else None
    if (
        complete
        and not force_overwrite_edited
        and edited_ids is not None
        and expected_ids <= edited_ids
    ):
        return ("edited", sorted(expected_ids))
    return None


def _log_skip_decision(
    image_path: Path, decision: tuple[str, list[str]]
) -> None:
    kind, recipe_ids = decision
    if kind == "edited":
        logger.warning(
            "Refusing to overwrite family-edited recipe(s) %s from %s; "
            "pass --force-overwrite-edited to override.",
            ", ".join(recipe_ids),
            image_path,
        )
    else:
        logger.info(
            "Skipping already-seeded file %s (%s)", image_path, recipe_ids[0]
        )


def _record_seeded_ids(
    existing_ids: Mapping[str, int] | set[str] | None,
    recipe_ids: set[str],
    page_count: int,
) -> None:
    if existing_ids is None or not recipe_ids:
        return
    if isinstance(existing_ids, MutableMapping):
        for recipe_id in recipe_ids:
            existing_ids[recipe_id] = page_count
    elif isinstance(existing_ids, set):
        existing_ids.update(recipe_ids)


def _base_id(data: bytes) -> str:
    return f"seed-{hashlib.sha256(data).hexdigest()[:32]}"


def seed_file(
    client: niquests.Session,
    image_path: Path,
    ocr: Any,
    *,
    account_id: str,
    database_id: str,
    bucket: str,
    max_new_tokens: int,
    author: str = "Jane Moore",
    meal_type: str = "",
    box: str = "",
    existing_ids: Mapping[str, int] | set[str] | None = None,
    edited_ids: set[str] | None = None,
    overwrite_existing: bool = False,
    force_overwrite_edited: bool = False,
    llm_agent: recipe_structurer.RecipeStructurerAgent | None = None,
) -> int:
    normalized_meal_type = normalize_meal_type(meal_type)
    normalized_box = normalize_box(box)
    data = image_path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    base_id = _base_id(data)

    existing_metadata = _normalize_existing_seeds(existing_ids)
    if existing_metadata is not None:
        decision = _skip_decision(
            base_id,
            existing_metadata,
            edited_ids,
            overwrite_existing=overwrite_existing,
            force_overwrite_edited=force_overwrite_edited,
        )
        if decision is not None:
            _log_skip_decision(image_path, decision)
            return 0

    # Run OCR before uploading anything to R2 so an OCR failure cannot leave
    # orphaned objects behind.
    pages = run_ocr.process_source_file(
        image_path,
        ocr,
        max_new_tokens,
    )

    page_plan: list[tuple[str, ProcessedPage]] = []
    skipped_existing: list[str] = []
    skipped_edited: list[str] = []
    for page in pages:
        recipe_id = (
            base_id if len(pages) == 1 else f"{base_id}-p{page.page_number}"
        )
        is_existing = existing_metadata is not None and recipe_id in existing_metadata
        if is_existing:
            if not overwrite_existing:
                skipped_existing.append(recipe_id)
                continue
            if (
                not force_overwrite_edited
                and edited_ids is not None
                and recipe_id in edited_ids
            ):
                skipped_edited.append(recipe_id)
                continue
        page_plan.append((recipe_id, page))

    if skipped_existing:
        logger.info(
            "Skipping already-seeded recipe page(s) %s from %s",
            ", ".join(sorted(skipped_existing)),
            image_path,
        )
    if skipped_edited:
        logger.warning(
            "Refusing to overwrite family-edited recipe(s) %s from %s; "
            "pass --force-overwrite-edited to override.",
            ", ".join(sorted(skipped_edited)),
            image_path,
        )
    if not page_plan:
        return 0

    if llm_agent is not None:
        structured = recipe_structurer.structure_pages_best_effort(
            [page for _, page in page_plan],
            agent=llm_agent,
            source_filename=image_path.name,
        )
        page_plan = [
            (recipe_id, page)
            for (recipe_id, _), page in zip(page_plan, structured, strict=True)
        ]

    object_key = f"originals/seed/{digest[:24]}/{_safe_filename(image_path.name)}"
    _r2_put(
        client,
        account_id,
        bucket,
        object_key,
        data,
        _content_type(image_path),
    )

    for recipe_id, page in page_plan:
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
                meal_type=normalized_meal_type,
                box=normalized_box,
            ),
        )
        _record_seeded_ids(existing_ids, {recipe_id}, len(pages))
        logger.info(
            "Seeded recipe %s from %s (page %s/%s)",
            recipe_id,
            image_path,
            page.page_number,
            page.page_count,
        )
    return len(page_plan)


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
        "--meal-type",
        default="",
        help="Optional meal type for seeded recipes (e.g. Appetizers, Desserts)",
    )
    parser.add_argument(
        "--box",
        default="",
        type=str.lower,
        choices=("", *VALID_BOXES),
        help="Optional recipe box for seeded recipes: brown or green",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help=(
            "Skip files whose deterministic seed ID already exists in D1 "
            "(default; retained for backwards compatibility)"
        ),
    )
    parser.add_argument(
        "--overwrite-existing",
        action="store_true",
        help="Update recipes that already exist in D1 instead of skipping them",
    )
    parser.add_argument(
        "--force-overwrite-edited",
        action="store_true",
        help=(
            "Allow --overwrite-existing to overwrite recipes that have human "
            "edits in recipe_edits"
        ),
    )
    recipe_structurer.add_llm_arguments(parser)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging()

    if args.overwrite_existing and args.skip_existing:
        logger.error("--skip-existing and --overwrite-existing cannot be combined.")
        return 2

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
        meal_type = normalize_meal_type(args.meal_type)
        box = normalize_box(args.box)
        max_new_tokens = validate_max_new_tokens(args.max_new_tokens)
        llm_config = recipe_structurer.resolve_llm_config(args)
        images = collect_images(args.paths)
    except (ValueError, FileNotFoundError) as exc:
        logger.error("Input validation failed: %s", exc)
        return 2

    if llm_config is not None:
        logger.info(
            "Post-OCR LLM structuring enabled (model=%s, url=%s)",
            llm_config.model,
            llm_config.base_url,
        )

    logger.info(
        "Seeding %d file(s) into D1 database %s (bucket %s)",
        len(images),
        args.database_id,
        args.bucket,
    )

    failures = 0
    seeded_pages = 0
    ocr: Any | None = None
    llm_agent = (
        recipe_structurer.build_structurer_agent(llm_config)
        if llm_config is not None
        else None
    )
    with build_cloudflare_client(args.token) as client:
        try:
            existing_ids = fetch_existing_seed_ids(
                client, args.account_id, args.database_id
            )
            logger.info("Found %d existing seeded recipe(s) in D1", len(existing_ids))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to query existing seed IDs: %s", exc)
            return 1

        edited_ids: set[str] | None = None
        if args.overwrite_existing and not args.force_overwrite_edited:
            try:
                edited_ids = fetch_edited_recipe_ids(
                    client, args.account_id, args.database_id
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Failed to query edited recipe IDs: %s", exc)
                return 1

        pending_images: list[Path] = []
        for image_path in images:
            try:
                base_id = _base_id(image_path.read_bytes())
            except OSError as exc:
                failures += 1
                logger.exception("Failed to read %s: %s", image_path, exc)
                continue
            decision = _skip_decision(
                base_id,
                existing_ids,
                edited_ids,
                overwrite_existing=args.overwrite_existing,
                force_overwrite_edited=args.force_overwrite_edited,
            )
            if decision is not None:
                _log_skip_decision(image_path, decision)
                continue
            pending_images.append(image_path)

        if not pending_images:
            logger.info("Nothing to seed; %d file(s) skipped.", len(images))
            return 1 if failures else 0

        try:
            for index, image_path in enumerate(pending_images, start=1):
                logger.info(
                    "Seeding file %d/%d: %s",
                    index,
                    len(pending_images),
                    image_path,
                )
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
                        meal_type=meal_type,
                        box=box,
                        existing_ids=existing_ids,
                        edited_ids=edited_ids,
                        overwrite_existing=args.overwrite_existing,
                        force_overwrite_edited=args.force_overwrite_edited,
                        llm_agent=llm_agent,
                    )
                except Exception as exc:  # noqa: BLE001 - keep seeding remaining files
                    failures += 1
                    logger.exception("Failed to seed %s: %s", image_path, exc)
                finally:
                    run_ocr.release_vram()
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
