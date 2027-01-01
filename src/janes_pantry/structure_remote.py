"""Backfill/restructure existing D1 recipes using a local OpenAI-compatible LLM."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass
from typing import Any

import niquests

from . import (
    OcrBlock,
    ProcessedPage,
    configure_logging,
    logger,
    positive_int,
    recipe_structurer,
    seed_remote,
)

_STRUCTURED_HEADINGS = frozenset({"ingredients", "directions"})


@dataclass(frozen=True)
class RemoteRecipe:
    """Minimal D1 recipe snapshot needed for LLM restructuring."""

    id: str
    title: str
    source_filename: str
    markdown: str
    source_page_number: int
    source_page_count: int
    blocks: tuple[OcrBlock, ...]


def _parse_bbox(raw: Any) -> tuple[int, ...]:
    if not isinstance(raw, str) or not raw.strip():
        return ()
    try:
        parsed = json.loads(raw)
    except ValueError:
        return ()
    if not isinstance(parsed, list):
        return ()
    coords: list[int] = []
    for item in parsed:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            return ()
        coords.append(int(round(float(item))))  # noqa: RUF046 - explicit int coercion
    return tuple(coords)


def is_already_structured(blocks: tuple[OcrBlock, ...]) -> bool:
    """Return True if a recipe already has structured Ingredients/Directions headings."""
    return any(
        block.label == "paragraph_title"
        and block.text.strip().lower() in _STRUCTURED_HEADINGS
        for block in blocks
    )


def fetch_remote_recipes(
    client: niquests.Session,
    account_id: str,
    database_id: str,
    *,
    recipe_ids: list[str] | None = None,
    box: str = "",
    meal_type: str = "",
) -> list[RemoteRecipe]:
    """Fetch recipes and their blocks from D1 using parameterized SQL."""
    conditions: list[str] = []
    params: list[Any] = []
    if recipe_ids:
        placeholders = ", ".join("?" for _ in recipe_ids)
        conditions.append(f"id IN ({placeholders})")
        params.extend(recipe_ids)
    if box:
        conditions.append("box = ?")
        params.append(box)
    if meal_type:
        conditions.append("LOWER(meal_type) = LOWER(?)")
        params.append(meal_type)

    where_sql = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    recipe_rows = seed_remote._d1_query_rows(
        client,
        account_id,
        database_id,
        "SELECT id, title, source_filename, markdown, "
        "source_page_number, source_page_count "
        f"FROM recipes{where_sql} ORDER BY created_at ASC, id ASC",
        params=params or None,
    )
    if not recipe_rows:
        return []

    ids = [str(row["id"]) for row in recipe_rows if row.get("id")]
    blocks_by_recipe: dict[str, list[OcrBlock]] = {recipe_id: [] for recipe_id in ids}
    # Chunk IN clauses to stay well below SQLite's bound-parameter limit.
    chunk_size = 50
    for start in range(0, len(ids), chunk_size):
        chunk = ids[start : start + chunk_size]
        placeholders = ", ".join("?" for _ in chunk)
        block_rows = seed_remote._d1_query_rows(
            client,
            account_id,
            database_id,
            "SELECT recipe_id, label, block_order, bbox_json, text "
            f"FROM recipe_blocks WHERE recipe_id IN ({placeholders}) "
            "ORDER BY recipe_id ASC, block_index ASC",
            params=chunk,
        )
        for row in block_rows:
            recipe_id = str(row.get("recipe_id") or "")
            if recipe_id not in blocks_by_recipe:
                continue
            text = str(row.get("text") or "").strip()
            if not text:
                continue
            raw_order = row.get("block_order")
            order = int(raw_order) if isinstance(raw_order, (int, float)) else None
            blocks_by_recipe[recipe_id].append(
                OcrBlock(
                    text=text,
                    label=str(row.get("label") or ""),
                    order=order,
                    box=_parse_bbox(row.get("bbox_json")),
                )
            )

    recipes: list[RemoteRecipe] = []
    for row in recipe_rows:
        recipe_id = str(row.get("id") or "")
        if not recipe_id:
            continue
        recipes.append(
            RemoteRecipe(
                id=recipe_id,
                title=str(row.get("title") or ""),
                source_filename=str(row.get("source_filename") or ""),
                markdown=str(row.get("markdown") or ""),
                source_page_number=int(row.get("source_page_number") or 1),
                source_page_count=int(row.get("source_page_count") or 1),
                blocks=tuple(blocks_by_recipe.get(recipe_id, ())),
            )
        )
    return recipes


def update_recipe_statements(
    recipe_id: str,
    structured_page: ProcessedPage,
    *,
    fallback_title: str,
) -> list[dict[str, Any]]:
    """Build atomic D1 statements updating only title, markdown, preview, blocks, and FTS."""
    now = seed_remote._utc_timestamp()
    title = (
        seed_remote._truncate(structured_page.title.strip(), 160)
        if structured_page.title and structured_page.title.strip()
        else seed_remote._title_from_blocks(structured_page.blocks, fallback_title)
    )
    preview = seed_remote._preview_from_blocks(structured_page.blocks, title)

    statements: list[dict[str, Any]] = [
        {
            "sql": (
                "UPDATE recipes "
                "SET title = ?, markdown = ?, preview = ?, updated_at = ? "
                "WHERE id = ?"
            ),
            "params": [title, structured_page.markdown, preview, now, recipe_id],
        },
        {
            "sql": "DELETE FROM recipe_blocks WHERE recipe_id = ?",
            "params": [recipe_id],
        },
    ]
    for block_index, block in enumerate(structured_page.blocks):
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
                    "\n".join(block.text for block in structured_page.blocks),
                ],
            },
        ]
    )
    return statements


def _print_dry_run(recipe: RemoteRecipe, updated: ProcessedPage) -> None:
    print(f"\n=== {recipe.id} ({recipe.source_filename}) ===")
    print(f"Title: {recipe.title!r} -> {(updated.title or recipe.title)!r}")
    for block in updated.blocks:
        prefix = f"[{block.label}]"
        print(f"  {prefix:18s} {block.text}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Restructure existing recipes in Cloudflare D1 using a local "
            "OpenAI-compatible LLM (protecting human-edited recipes by default)."
        )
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
        "--token",
        default=os.environ.get("CLOUDFLARE_API_TOKEN"),
        help="Cloudflare API token (default: CLOUDFLARE_API_TOKEN)",
    )
    parser.add_argument(
        "--recipe-id",
        action="append",
        dest="recipe_ids",
        default=None,
        help="Target one or more specific recipe IDs (repeatable)",
    )
    parser.add_argument(
        "--box",
        default="",
        type=str.lower,
        choices=("", *seed_remote.VALID_BOXES),
        help="Only process recipes from the given box: brown or green",
    )
    parser.add_argument(
        "--meal-type",
        default="",
        help="Only process recipes matching this meal type (case-insensitive)",
    )
    parser.add_argument(
        "--only-unstructured",
        action="store_true",
        help="Skip recipes that already have Ingredients/Directions headings",
    )
    parser.add_argument(
        "--limit",
        type=positive_int,
        default=None,
        help="Process at most N matching recipes",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print structured results without updating D1",
    )
    parser.add_argument(
        "--force-edited",
        action="store_true",
        help="Also restructure recipes that have human edits in recipe_edits",
    )
    recipe_structurer.add_llm_arguments(parser)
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

    try:
        box = seed_remote.normalize_box(args.box)
        meal_type = seed_remote.normalize_meal_type(args.meal_type)
        llm_config = recipe_structurer.resolve_llm_config(args, required=True)
    except ValueError as exc:
        logger.error("%s", exc)
        return 2

    assert llm_config is not None
    logger.info(
        "Structuring D1 recipes with %s at %s%s",
        llm_config.model,
        llm_config.base_url,
        " (dry-run)" if args.dry_run else "",
    )

    updated_count = 0
    skipped_count = 0
    failures = 0
    llm_agent = recipe_structurer.build_structurer_agent(llm_config)

    with seed_remote.build_cloudflare_client(args.token) as cf_client:

        try:
            recipes = fetch_remote_recipes(
                cf_client,
                args.account_id,
                args.database_id,
                recipe_ids=args.recipe_ids,
                box=box,
                meal_type=meal_type,
            )
            edited_ids = (
                set()
                if args.force_edited
                else seed_remote.fetch_edited_recipe_ids(
                    cf_client, args.account_id, args.database_id
                )
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to fetch recipes from D1: %s", exc)
            return 1

        candidates: list[RemoteRecipe] = []
        for recipe in recipes:
            if not recipe.blocks:
                skipped_count += 1
                logger.info("Skipping %s (%s): no blocks", recipe.id, recipe.title)
                continue
            if recipe.id in edited_ids:
                skipped_count += 1
                logger.info(
                    "Skipping family-edited recipe %s (%s); pass --force-edited to override",
                    recipe.id,
                    recipe.title,
                )
                continue
            if args.only_unstructured and is_already_structured(recipe.blocks):
                skipped_count += 1
                logger.info(
                    "Skipping already-structured recipe %s (%s)",
                    recipe.id,
                    recipe.title,
                )
                continue
            candidates.append(recipe)

        if args.limit is not None:
            candidates = candidates[: args.limit]

        if not candidates:
            logger.info(
                "Nothing to structure (%d recipe(s) skipped).", skipped_count
            )
            return 0

        for index, recipe in enumerate(candidates, start=1):
            logger.info(
                "Structuring recipe %d/%d: %s (%s)",
                index,
                len(candidates),
                recipe.id,
                recipe.title,
            )
            page = ProcessedPage(
                page_number=recipe.source_page_number,
                page_count=recipe.source_page_count,
                markdown=recipe.markdown,
                blocks=recipe.blocks,
                title=recipe.title,
            )
            try:
                structured = recipe_structurer.structure_page_with_llm(
                    llm_agent,
                    page,
                    source_filename=recipe.source_filename,
                    fallback_title=recipe.title,
                )
                if args.dry_run:
                    _print_dry_run(recipe, structured)
                else:
                    statements = update_recipe_statements(
                        recipe.id,
                        structured,
                        fallback_title=recipe.title,
                    )
                    seed_remote._d1_batch(
                        cf_client, args.account_id, args.database_id, statements
                    )
                updated_count += 1
            except Exception as exc:  # noqa: BLE001 - continue batch on single failure
                failures += 1
                logger.exception(
                    "Failed to structure recipe %s (%s): %s",
                    recipe.id,
                    recipe.title,
                    exc,
                )

    logger.info(
        "Structuring finished: %d %s, %d skipped, %d failure(s)",
        updated_count,
        "previewed" if args.dry_run else "updated",
        skipped_count,
        failures,
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
