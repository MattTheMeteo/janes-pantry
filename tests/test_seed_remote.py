"""Fast tests for the remote seed helper SQL generation."""

from __future__ import annotations

from janes_pantry import seed_remote


def test_safe_filename() -> None:
    assert (
        seed_remote._safe_filename("Grandma's soup (1).jpg") == "Grandma_s_soup__1_.jpg"
    )


def test_page_statements_include_recipe_and_blocks() -> None:
    statements = seed_remote._page_statements(
        recipe_id="seed-123",
        source_filename="card.jpg",
        original_key="originals/seed/abc/card.jpg",
        page={
            "title": "Soup",
            "preview": "1 cup water",
            "markdown": "# Soup",
            "page_number": 2,
            "page_count": 3,
            "blocks": [
                {
                    "text": "Soup",
                    "label": "paragraph_title",
                    "order": 1,
                    "box": [1, 2, 3, 4],
                }
            ],
        },
    )

    assert statements[0]["sql"].startswith("DELETE FROM recipe_blocks")
    assert statements[2]["sql"].startswith("INSERT INTO recipes")
    assert statements[2]["params"][:4] == ["seed-123", "Soup", "Jane Moore", "card.jpg"]
    assert statements[2]["params"][7:9] == [2, 3]
    assert statements[3]["sql"].startswith("INSERT INTO recipe_blocks")
    assert statements[3]["params"] == [
        "seed-123",
        0,
        "paragraph_title",
        1,
        "[1, 2, 3, 4]",
        "Soup",
    ]


def test_page_statements_use_requested_author() -> None:
    statements = seed_remote._page_statements(
        recipe_id="seed-456",
        source_filename="soup.jpg",
        original_key="originals/seed/def/soup.jpg",
        page={"title": "Soup", "blocks": []},
        author="Jane Moore's sister",
    )

    assert statements[2]["params"][2] == "Jane Moore's sister"
