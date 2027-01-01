"""Focused tests for PydanticAI recipe structuring and D1 backfill logic."""

from typing import Any

import niquests
import pytest
from http_mock import mock_response, mount_mock, request_json
from pydantic import ValidationError
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from janes_pantry import recipe_structurer, seed_remote, structure_remote
from janes_pantry.models import OcrBlock, ProcessedPage


def _test_agent(custom_output_args: dict[str, Any]) -> recipe_structurer.RecipeStructurerAgent:
    return Agent(
        TestModel(custom_output_args=custom_output_args),
        output_type=recipe_structurer.StructuredRecipe,
    )


def test_structured_recipe_rejects_empty_content() -> None:
    with pytest.raises(ValidationError, match="at least one ingredient"):
        recipe_structurer.StructuredRecipe(title="Empty")


def test_structured_recipe_to_page_matches_html_table_boxes_and_renders_blocks() -> None:
    source_blocks = (
        OcrBlock(
            text="Nutted Three\nCheese Log",
            label="header",
            order=0,
            box=(10, 10, 500, 100),
        ),
        OcrBlock(
            text=(
                "<table><tr><td>4 ozs. shredded cheddar cheese</td>"
                "<td>1 oz. blue cheese</td></tr>"
                "<tr><td colspan='2'>Process until smooth.</td></tr></table>"
            ),
            label="table",
            order=1,
            box=(20, 120, 900, 700),
        ),
    )
    page = ProcessedPage(
        page_number=1,
        page_count=1,
        markdown="raw",
        blocks=source_blocks,
        display_jpeg=b"\xff\xd8jpg",
    )
    structured = recipe_structurer.StructuredRecipe(
        title="Nutted Three Cheese Log",
        notes=["Yield: 12 portions"],
        ingredient_groups=[
            recipe_structurer.IngredientGroup(
                heading="",
                items=["4 ozs. shredded cheddar cheese", "1 oz. blue cheese"],
            )
        ],
        directions=["Process until smooth."],
    )

    updated = recipe_structurer.structured_recipe_to_page(page, structured)
    assert updated.title == "Nutted Three Cheese Log"
    assert updated.display_jpeg == b"\xff\xd8jpg"
    assert [(b.label, b.text) for b in updated.blocks] == [
        ("abstract", "Yield: 12 portions"),
        ("paragraph_title", "Ingredients"),
        ("text", "4 ozs. shredded cheddar cheese"),
        ("text", "1 oz. blue cheese"),
        ("paragraph_title", "Directions"),
        ("text", "Process until smooth."),
    ]
    # Ingredients/steps matched back to the table's bbox; synthetic headings have empty box.
    assert updated.blocks[1].box == ()
    assert updated.blocks[2].box == (20, 120, 900, 700)
    assert updated.blocks[5].box == (20, 120, 900, 700)
    assert "# Nutted Three Cheese Log" in updated.markdown
    assert "- 1 oz. blue cheese" in updated.markdown
    assert "1. Process until smooth." in updated.markdown


def test_request_structured_recipe_returns_typed_structured_recipe() -> None:
    agent = _test_agent(
        {
            "title": "Wingard's Cheese Log",
            "notes": [],
            "ingredient_groups": [
                {"heading": "", "items": ["8 oz Cream Cheese", "3 oz blue cheese"]}
            ],
            "directions": ["Roll into ball and coat in nuts."],
        }
    )
    recipe = recipe_structurer.request_structured_recipe(
        agent,
        (OcrBlock(text="8 oz Cream Cheese\n3 oz blue cheese", label="text"),),
        source_filename="wingard.pdf",
    )

    assert isinstance(recipe, recipe_structurer.StructuredRecipe)
    assert recipe.title == "Wingard's Cheese Log"
    assert recipe.ingredient_groups[0].items == ["8 oz Cream Cheese", "3 oz blue cheese"]


def test_structure_pages_best_effort_keeps_raw_page_on_agent_error() -> None:
    raw_page = ProcessedPage(
        page_number=1,
        page_count=1,
        markdown="# Raw",
        blocks=(OcrBlock(text="8 oz Cream Cheese", label="text"),),
    )

    def failing_model(
        messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        raise RuntimeError("local LLM unavailable")

    agent: recipe_structurer.RecipeStructurerAgent = Agent(
        FunctionModel(failing_model),
        output_type=recipe_structurer.StructuredRecipe,
    )
    result = recipe_structurer.structure_pages_best_effort(
        [raw_page],
        agent=agent,
        source_filename="cheese.pdf",
    )
    assert result == [raw_page]


def test_build_structurer_agent_configures_native_json_schema_profile() -> None:
    config = recipe_structurer.LlmConfig(
        base_url="http://localhost:11434/v1/chat/completions",
        model="qwen2.5:7b",
        timeout=90.0,
    )
    agent = recipe_structurer.build_structurer_agent(config)
    assert agent.model is not None
    assert not isinstance(agent.model, str)
    assert agent.model.model_name == "qwen2.5:7b"
    assert agent.model.profile.get("supports_json_schema_output") is True
    assert agent.model.profile.get("default_structured_output_mode") == "native"
    with agent.override(
        model=TestModel(
            custom_output_args={
                "title": "Dip",
                "notes": [],
                "ingredient_groups": [{"heading": "", "items": ["1 cup dip"]}],
                "directions": [],
            }
        )
    ):
        assert agent.run_sync("dip").output.title == "Dip"


def test_fallback_title_and_preview_handle_headers_numbers_and_html_tables() -> None:
    nutted_blocks = (
        OcrBlock(text="Nutted Three\nCheese Log", label="header"),
        OcrBlock(
            text="<table><tr><td>4 ozs. cheddar</td><td>1 oz. blue cheese</td></tr></table>",
            label="table",
        ),
    )
    assert seed_remote._title_from_blocks(nutted_blocks, "fallback") == (
        "Nutted Three Cheese Log"
    )
    preview = seed_remote._preview_from_blocks(
        nutted_blocks, "Nutted Three Cheese Log"
    )
    assert "<table>" not in preview
    assert "4 ozs. cheddar" in preview

    crab_blocks = (
        OcrBlock(text="4", label="number"),
        OcrBlock(
            text="<table><tr><td>FREEZE AHEAD CRAB</td></tr><tr><td>1 stick butter</td></tr></table>",
            label="table",
        ),
    )
    assert seed_remote._title_from_blocks(crab_blocks, "fallback") == (
        "FREEZE AHEAD CRAB"
    )

    structured_blocks = (
        OcrBlock(text="Ingredients", label="paragraph_title"),
        OcrBlock(text="8 oz Cream Cheese", label="text"),
        OcrBlock(text="Directions", label="paragraph_title"),
        OcrBlock(text="Roll in nuts.", label="text"),
    )
    structured_preview = seed_remote._preview_from_blocks(
        structured_blocks, "Cheese Log"
    )
    assert structured_preview == "8 oz Cream Cheese · Roll in nuts."


def test_structure_remote_skips_edited_and_structured_and_respects_dry_run(
    monkeypatch: Any,
) -> None:
    cf_writes: list[dict[str, Any]] = []

    def cf_handler(request: niquests.PreparedRequest) -> niquests.Response:
        body = request_json(request)
        if "batch" in body:
            cf_writes.append(body)
            return mock_response(200, json_body={"success": True})
        sql = body.get("sql", "")
        if "FROM recipes " in sql or sql.endswith("FROM recipes ORDER BY created_at ASC, id ASC"):
            return mock_response(
                200,
                json_body={
                    "success": True,
                    "result": [
                        {
                            "results": [
                                {
                                    "id": "r-edited",
                                    "title": "Wingard's Cheese Log",
                                    "source_filename": "wingard.pdf",
                                    "markdown": "",
                                    "source_page_number": 1,
                                    "source_page_count": 1,
                                },
                                {
                                    "id": "r-already",
                                    "title": "Already Done",
                                    "source_filename": "done.pdf",
                                    "markdown": "",
                                    "source_page_number": 1,
                                    "source_page_count": 1,
                                },
                                {
                                    "id": "r-raw",
                                    "title": "Nutted Three",
                                    "source_filename": "nutted.pdf",
                                    "markdown": "",
                                    "source_page_number": 1,
                                    "source_page_count": 1,
                                },
                            ]
                        }
                    ],
                },
            )
        if "FROM recipe_blocks" in sql:
            return mock_response(
                200,
                json_body={
                    "success": True,
                    "result": [
                        {
                            "results": [
                                {
                                    "recipe_id": "r-edited",
                                    "label": "text",
                                    "block_order": 0,
                                    "bbox_json": "[]",
                                    "text": "8 oz Cream Cheese",
                                },
                                {
                                    "recipe_id": "r-already",
                                    "label": "paragraph_title",
                                    "block_order": 0,
                                    "bbox_json": "[]",
                                    "text": "Ingredients",
                                },
                                {
                                    "recipe_id": "r-raw",
                                    "label": "header",
                                    "block_order": 0,
                                    "bbox_json": "[10, 10, 200, 50]",
                                    "text": "Nutted Three\nCheese Log",
                                },
                                {
                                    "recipe_id": "r-raw",
                                    "label": "table",
                                    "block_order": 1,
                                    "bbox_json": "[10, 60, 400, 300]",
                                    "text": "<table><tr><td>1 oz. blue cheese</td></tr></table>",
                                },
                            ]
                        }
                    ],
                },
            )
        if "FROM recipe_edits" in sql:
            return mock_response(
                200,
                json_body={
                    "success": True,
                    "result": [{"results": [{"recipe_id": "r-edited"}]}],
                },
            )
        raise AssertionError(f"Unexpected D1 SQL: {sql}")

    llm_calls = 0

    def fake_model(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal llm_calls
        llm_calls += 1
        return ModelResponse(
            parts=[
                TextPart(
                    '{"title":"Nutted Three Cheese Log","notes":[],'
                    '"ingredient_groups":[{"heading":"","items":["1 oz. blue cheese"]}],'
                    '"directions":["Mix well."]}'
                )
            ]
        )

    real_cf_client = seed_remote.build_cloudflare_client
    monkeypatch.setattr(
        seed_remote,
        "build_cloudflare_client",
        lambda token: mount_mock(real_cf_client(token), cf_handler),
    )
    monkeypatch.setattr(
        recipe_structurer,
        "build_structurer_agent",
        lambda cfg: Agent(
            FunctionModel(fake_model),
            output_type=recipe_structurer.StructuredRecipe,
        ),
    )

    base_args = [
        "--account-id",
        "acct",
        "--database-id",
        "db",
        "--token",
        "tok",
        "--llm-url",
        "http://localhost:11434/v1",
        "--llm-model",
        "qwen2.5:7b",
        "--only-unstructured",
    ]

    # Dry-run calls LLM only for r-raw and makes zero D1 writes.
    assert structure_remote.main([*base_args, "--dry-run"]) == 0
    assert llm_calls == 1
    assert cf_writes == []

    # Live run writes one atomic D1 batch updating r-raw.
    assert structure_remote.main(base_args) == 0
    assert llm_calls == 2
    assert len(cf_writes) == 1
    update_stmt = cf_writes[0]["batch"][0]
    assert update_stmt["sql"].startswith("UPDATE recipes SET title = ?")
    assert update_stmt["params"][0] == "Nutted Three Cheese Log"
    assert update_stmt["params"][4] == "r-raw"
