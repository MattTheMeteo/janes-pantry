"""Local SQLite persistence for CLI OCR runs."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .models import OcrBlock

SQLITE_FILENAME = "ocr_results.db"

_DATABASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS ocr_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    input_path TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    output_prefix TEXT NOT NULL,
    text TEXT NOT NULL,
    markdown TEXT NOT NULL,
    lines_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (input_path, page_number)
);
CREATE TABLE IF NOT EXISTS ocr_blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL REFERENCES ocr_pages(id) ON DELETE CASCADE,
    block_index INTEGER NOT NULL,
    label TEXT NOT NULL,
    block_order INTEGER,
    bbox_json TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ocr_blocks_page_id ON ocr_blocks(page_id);
"""


def _create_database_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_DATABASE_SCHEMA)


@contextmanager
def open_ocr_database(db_path: Path) -> Generator[sqlite3.Connection]:
    """Open ``db_path``, ensure schema exists, and close it on exit."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        _create_database_schema(conn)
        yield conn
    finally:
        conn.close()


def _normalize_blocks(
    lines: list[OcrBlock] | list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        block.to_dict() if isinstance(block, OcrBlock) else block for block in lines
    ]


def _canonical_input_path(input_path: str | Path) -> str:
    return str(input_path.resolve()) if isinstance(input_path, Path) else input_path


def save_ocr_result_to_conn(
    conn: sqlite3.Connection,
    *,
    input_path: str | Path,
    page_number: int,
    page_count: int,
    output_prefix: str,
    lines: list[OcrBlock] | list[dict[str, Any]],
    markdown: str,
) -> None:
    """Insert or update one page's OCR result on an open SQLite connection."""
    canonical_path = _canonical_input_path(input_path)
    normalized = _normalize_blocks(lines)
    text = "\n".join(str(line.get("text", "")) for line in normalized)
    lines_json = json.dumps(normalized, ensure_ascii=False)
    created_at = datetime.now(UTC).isoformat(timespec="seconds")

    with conn:
        row = conn.execute(
            """
            INSERT INTO ocr_pages (
                input_path, page_number, page_count, output_prefix,
                text, markdown, lines_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(input_path, page_number) DO UPDATE SET
                page_count = excluded.page_count,
                output_prefix = excluded.output_prefix,
                text = excluded.text,
                markdown = excluded.markdown,
                lines_json = excluded.lines_json,
                created_at = excluded.created_at
            RETURNING id
            """,
            (
                canonical_path,
                page_number,
                page_count,
                output_prefix,
                text,
                markdown,
                lines_json,
                created_at,
            ),
        ).fetchone()
        if row is None:
            raise RuntimeError("SQLite did not return an id for the saved OCR page")
        page_id = int(row[0])
        conn.execute("DELETE FROM ocr_blocks WHERE page_id = ?", (page_id,))
        conn.executemany(
            """
            INSERT INTO ocr_blocks (
                page_id, block_index, label, block_order, bbox_json, text
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    page_id,
                    block_index,
                    str(line.get("label") or ""),
                    line.get("order"),
                    json.dumps(line.get("box", []), ensure_ascii=False),
                    str(line.get("text", "")),
                )
                for block_index, line in enumerate(normalized)
            ],
        )
        conn.execute(
            """
            DELETE FROM ocr_blocks
            WHERE page_id IN (
                SELECT id FROM ocr_pages
                WHERE input_path = ? AND page_number > ?
            )
            """,
            (canonical_path, page_number),
        )
        conn.execute(
            "DELETE FROM ocr_pages WHERE input_path = ? AND page_number > ?",
            (canonical_path, page_number),
        )


def save_ocr_result(
    db_path: Path,
    *,
    input_path: str | Path,
    page_number: int,
    page_count: int,
    output_prefix: str,
    lines: list[OcrBlock] | list[dict[str, Any]],
    markdown: str,
) -> None:
    """Convenience wrapper that opens ``db_path`` and saves one page."""
    with open_ocr_database(db_path) as conn:
        save_ocr_result_to_conn(
            conn,
            input_path=input_path,
            page_number=page_number,
            page_count=page_count,
            output_prefix=output_prefix,
            lines=lines,
            markdown=markdown,
        )
