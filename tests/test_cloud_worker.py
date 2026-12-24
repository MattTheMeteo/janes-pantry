"""Fast unit tests for the cloud worker helpers."""

from __future__ import annotations

from janes_pantry import cloud_worker


def test_title_and_preview_helpers() -> None:
    lines = [
        {"text": "Jane's Pantry", "label": "header"},
        {"text": "Grandma's Cornbread", "label": "paragraph_title"},
        {"text": "1 cup cornmeal", "label": "text"},
        {"text": "1 cup flour", "label": "text"},
    ]

    title = cloud_worker._title_from_lines(lines, "card")
    assert title == "Grandma's Cornbread"
    preview = cloud_worker._preview_from_lines(lines, title)
    assert preview.startswith("Jane's Pantry · 1 cup cornmeal")
    assert "Grandma's Cornbread" not in preview


def test_title_falls_back_to_first_text_line_or_filename() -> None:
    assert (
        cloud_worker._title_from_lines(
            [{"text": "Simple Pancakes", "label": "text"}], "card"
        )
        == "Simple Pancakes"
    )
    assert cloud_worker._title_from_lines([], "card") == "card"
