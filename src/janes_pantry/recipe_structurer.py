"""Post-OCR recipe structuring using PydanticAI with a local OpenAI-compatible LLM."""

from __future__ import annotations

import argparse
import html
import os
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, Field, model_validator
from pydantic_ai import Agent, ModelSettings
from pydantic_ai._json_schema import InlineDefsJsonSchemaTransformer
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers.openai import OpenAIProvider

from .logging import logger
from .models import OcrBlock, ProcessedPage

DEFAULT_LLM_TIMEOUT = 120.0
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WORD_RE = re.compile(r"[a-z0-9]+")

_SYSTEM_INSTRUCTIONS = """\
You clean and structure raw OCR output from scanned handwritten recipe cards,
typed index cards, and magazine/newspaper recipe clippings.

Rules:
1. Extract a clean recipe `title`:
   - Join multi-line titles (e.g. "Nutted Three\\nCheese Log" -> "Nutted Three Cheese Log").
   - Ignore page numbers (e.g. "4"), newspaper page references (e.g. "From Page F1"),
     and decorative headers as the title.
   - If this page is a continuation (e.g. page 2 of 2) with no clear title, use the
     best short descriptive title from the text or keep the fallback title.
2. Put yield, servings, prep/cook times, or brief headnotes/tips in `notes` (one short
   string per note).
3. Put ingredients in `ingredient_groups`:
   - Use a single group with `heading: ""` unless the card clearly splits ingredients
     into named parts (e.g. "Cake" and "Frosting").
   - Put exactly ONE ingredient per entry in `items`.
   - When raw OCR contains an HTML `<table>`, unpack every cell carefully:
     * Side-by-side two-column ingredient lists (e.g. cheddar | blue cheese) become
       separate items in `items`.
     * Quantity + ingredient column pairs (e.g. "2 cups each" | "corn cereal and
       sesame snack sticks") should be combined into one item:
       "2 cups each corn cereal and sesame snack sticks".
     * Full-width direction paragraphs inside table cells belong in `directions`,
       not `ingredient_groups`.
4. Put preparation instructions in `directions`:
   - Unwrap mid-sentence line breaks caused by narrow columns.
   - Split distinct steps into separate entries (one actionable step or short
     paragraph per entry).
5. Light OCR typo cleanup ONLY:
   - Fix obvious OCR misreads when unambiguous in cooking context (e.g.
     "teap. Gaelic Powder" -> "tsp. Garlic Powder", "Worcestershire Sau" ->
     "Worcestershire Sauce", "1 stick of bitter" -> "1 stick of butter").
   - NEVER invent, guess, or add ingredients, quantities, temperatures, or steps that
     are not present in the OCR text. Preserve the original recipe's phrasing and
     quantities faithfully.
"""


class IngredientGroup(BaseModel):
    """One ingredient list (optionally named, e.g. 'Frosting')."""

    heading: str = Field(
        default="",
        description="Optional subsection heading, or empty string for the main list.",
    )
    items: list[str] = Field(
        default_factory=list,
        description="Individual ingredients, one item per entry.",
    )


class StructuredRecipe(BaseModel):
    """Validated structured output returned directly by the PydanticAI agent."""

    title: str = Field(
        default="",
        description="Clean recipe title.",
    )
    notes: list[str] = Field(
        default_factory=list,
        description="Yield, prep/cook times, or short headnotes/tips.",
    )
    ingredient_groups: list[IngredientGroup] = Field(
        default_factory=list,
        description="Ingredient groups, each with one ingredient per item.",
    )
    directions: list[str] = Field(
        default_factory=list,
        description="Preparation steps, unwrapped into clean sentences/steps.",
    )

    @model_validator(mode="after")
    def _require_non_empty_content(self) -> StructuredRecipe:
        has_notes = any(_clean_text(note) for note in self.notes)
        has_ingredients = any(
            _clean_text(item)
            for group in self.ingredient_groups
            for item in group.items
        )
        has_directions = any(_clean_text(step) for step in self.directions)
        if not (has_notes or has_ingredients or has_directions):
            raise ValueError(
                "StructuredRecipe must include at least one ingredient, direction, or note."
            )
        return self


type RecipeStructurerAgent = Agent[None, StructuredRecipe]


@dataclass(frozen=True)
class LlmConfig:
    """Connection settings for an OpenAI-compatible local LLM endpoint."""

    base_url: str
    model: str
    api_key: str = "local"
    timeout: float = DEFAULT_LLM_TIMEOUT


def add_llm_arguments(parser: argparse.ArgumentParser) -> None:
    """Register shared CLI options for optional post-OCR LLM structuring."""
    parser.add_argument(
        "--llm-url",
        default=None,
        help=(
            "OpenAI-compatible base URL for local LLM structuring "
            "(e.g. http://localhost:11434/v1; defaults to LLM_BASE_URL)"
        ),
    )
    parser.add_argument(
        "--llm-model",
        default=None,
        help=(
            "Model name for local LLM structuring "
            "(e.g. qwen3:8b, qwen2.5:7b; defaults to LLM_MODEL)"
        ),
    )
    parser.add_argument(
        "--llm-api-key",
        default=None,
        help="Optional API key for the LLM endpoint (defaults to LLM_API_KEY)",
    )
    parser.add_argument(
        "--llm-timeout",
        type=float,
        default=None,
        help=(
            f"HTTP timeout in seconds for each LLM call "
            f"(default: LLM_TIMEOUT or {int(DEFAULT_LLM_TIMEOUT)})"
        ),
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Disable LLM structuring even if LLM_BASE_URL / LLM_MODEL are set",
    )


def resolve_llm_config(
    args: argparse.Namespace, *, required: bool = False
) -> LlmConfig | None:
    """Build an ``LlmConfig`` from CLI args and environment variables."""
    if getattr(args, "no_llm", False):
        if required:
            raise ValueError("LLM structuring cannot be disabled for this command.")
        return None

    base_url = (
        getattr(args, "llm_url", None) or os.environ.get("LLM_BASE_URL") or ""
    ).strip()
    model = (
        getattr(args, "llm_model", None) or os.environ.get("LLM_MODEL") or ""
    ).strip()
    api_key = (
        getattr(args, "llm_api_key", None)
        or os.environ.get("LLM_API_KEY")
        or "local"
    ).strip()

    raw_timeout = getattr(args, "llm_timeout", None)
    if raw_timeout is None:
        env_timeout = (os.environ.get("LLM_TIMEOUT") or "").strip()
        if env_timeout:
            try:
                raw_timeout = float(env_timeout)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid LLM_TIMEOUT value {env_timeout!r}: expected a number."
                ) from exc
        else:
            raw_timeout = DEFAULT_LLM_TIMEOUT
    if raw_timeout <= 0:
        raise ValueError(f"LLM timeout must be positive, got {raw_timeout!r}.")

    if not base_url and not model:
        if required:
            raise ValueError(
                "Missing LLM configuration. Pass --llm-url and --llm-model "
                "(or set LLM_BASE_URL and LLM_MODEL)."
            )
        return None

    if bool(base_url) != bool(model):
        raise ValueError(
            "Both --llm-url (LLM_BASE_URL) and --llm-model (LLM_MODEL) must be "
            "provided together."
        )

    return LlmConfig(
        base_url=base_url,
        model=model,
        api_key=api_key or "local",
        timeout=raw_timeout,
    )


def build_structurer_agent(config: LlmConfig) -> RecipeStructurerAgent:
    """Create a PydanticAI agent returning a validated ``StructuredRecipe``."""
    base_url = config.base_url.rstrip("/")
    if base_url.endswith("/chat/completions"):
        base_url = base_url.removesuffix("/chat/completions")

    profile = OpenAIModelProfile(
        supports_json_schema_output=True,
        supports_json_object_output=True,
        default_structured_output_mode="native",
        json_schema_transformer=InlineDefsJsonSchemaTransformer,
    )
    model = OpenAIChatModel(
        config.model,
        provider=OpenAIProvider(base_url=base_url, api_key=config.api_key),
        profile=profile,
    )
    return Agent(
        model,
        output_type=StructuredRecipe,
        instructions=_SYSTEM_INSTRUCTIONS,
        model_settings=ModelSettings(temperature=0.0, timeout=config.timeout),
        retries=2,
    )


def strip_html(text: str) -> str:
    """Convert raw HTML fragments (like PaddleOCR ``<table>`` blocks) into plain text."""
    if "<" not in text:
        return text
    cleaned = re.sub(r"</(?:tr|p|div|li|br)\s*>", "\n", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</t[dh]\s*>", "  ", cleaned, flags=re.IGNORECASE)
    cleaned = _HTML_TAG_RE.sub("", cleaned)
    return html.unescape(cleaned)


def _clean_text(value: str) -> str:
    return " ".join(value.split()).strip()


def _tokenize(text: str) -> set[str]:
    return set(_WORD_RE.findall(strip_html(text).lower()))


def match_source_box(
    text: str, source_blocks: Sequence[OcrBlock]
) -> tuple[int, ...]:
    """Return the bounding box of the source OCR block that best matches ``text``."""
    target_tokens = _tokenize(text)
    if not target_tokens:
        return ()

    best_box: tuple[int, ...] = ()
    best_score = 0.0
    for block in source_blocks:
        if len(block.box) < 4:
            continue
        source_tokens = _tokenize(block.text)
        if not source_tokens:
            continue
        overlap = len(target_tokens & source_tokens)
        if overlap == 0:
            continue
        # Favor blocks that contain a high fraction of the target line's words,
        # breaking ties toward tighter/more specific source blocks.
        coverage = overlap / len(target_tokens)
        precision = overlap / len(source_tokens)
        score = coverage + 0.15 * precision
        if score > best_score:
            best_score = score
            best_box = block.box
    return best_box


def build_user_prompt(
    blocks: Sequence[OcrBlock],
    *,
    source_filename: str = "",
    page_number: int = 1,
    page_count: int = 1,
    existing_title: str = "",
) -> str:
    """Format raw OCR blocks into a compact prompt for the local LLM."""
    header_parts = []
    if source_filename:
        header_parts.append(f"Source file: {source_filename}")
    if page_count > 1:
        header_parts.append(f"Page {page_number} of {page_count}")
    if existing_title:
        header_parts.append(f"Current title guess: {existing_title}")

    lines: list[str] = []
    if header_parts:
        lines.append(" | ".join(header_parts))
        lines.append("")
    lines.append("Raw OCR blocks in reading order:")
    for index, block in enumerate(blocks, start=1):
        label = block.label or "text"
        lines.append(f"[{index}] ({label})")
        lines.append(block.text)
        lines.append("")
    return "\n".join(lines).strip()


def request_structured_recipe(
    agent: RecipeStructurerAgent,
    blocks: Sequence[OcrBlock],
    *,
    source_filename: str = "",
    page_number: int = 1,
    page_count: int = 1,
    existing_title: str = "",
) -> StructuredRecipe:
    """Run the PydanticAI agent and return a validated ``StructuredRecipe``."""
    user_prompt = build_user_prompt(
        blocks,
        source_filename=source_filename,
        page_number=page_number,
        page_count=page_count,
        existing_title=existing_title,
    )
    return agent.run_sync(user_prompt).output


def render_structured_markdown(recipe: StructuredRecipe, title: str) -> str:
    """Render clean Markdown from a ``StructuredRecipe``."""
    sections: list[str] = [f"# {title}"]
    notes = [_clean_text(note) for note in recipe.notes if _clean_text(note)]
    if notes:
        sections.append("\n".join(f"> {note}" for note in notes))

    non_empty_groups = [
        (
            _clean_text(group.heading),
            [_clean_text(item) for item in group.items if _clean_text(item)],
        )
        for group in recipe.ingredient_groups
    ]
    non_empty_groups = [(h, items) for h, items in non_empty_groups if items]
    if non_empty_groups:
        sections.append("## Ingredients")
        for heading, items in non_empty_groups:
            if heading and heading.lower() != "ingredients":
                sections.append(f"### {heading}")
            sections.append("\n".join(f"- {item}" for item in items))

    steps = [_clean_text(step) for step in recipe.directions if _clean_text(step)]
    if steps:
        sections.append("## Directions")
        sections.append(
            "\n".join(f"{index}. {step}" for index, step in enumerate(steps, start=1))
        )

    return "\n\n".join(sections) + "\n"


def structured_recipe_to_blocks(
    recipe: StructuredRecipe,
    source_blocks: Sequence[OcrBlock],
) -> tuple[OcrBlock, ...]:
    """Convert a ``StructuredRecipe`` into checkable ``OcrBlock`` entries."""
    out: list[OcrBlock] = []
    order = 0

    def push(text: str, label: str, *, match_box: bool = True) -> None:
        nonlocal order
        cleaned = _clean_text(text)
        if not cleaned:
            return
        box = match_source_box(cleaned, source_blocks) if match_box else ()
        out.append(OcrBlock(text=cleaned, label=label, order=order, box=box))
        order += 1

    for note in recipe.notes:
        push(note, "abstract")

    non_empty_groups = [
        (
            _clean_text(group.heading),
            [_clean_text(item) for item in group.items if _clean_text(item)],
        )
        for group in recipe.ingredient_groups
    ]
    non_empty_groups = [(h, items) for h, items in non_empty_groups if items]

    if non_empty_groups:
        push("Ingredients", "paragraph_title", match_box=False)
        for heading, items in non_empty_groups:
            if heading and heading.lower() != "ingredients":
                push(heading, "paragraph_title")
            for item in items:
                push(item, "text")

    steps = [_clean_text(step) for step in recipe.directions if _clean_text(step)]
    if steps:
        push("Directions", "paragraph_title", match_box=False)
        for step in steps:
            push(step, "text")

    return tuple(out)


def structured_recipe_to_page(
    page: ProcessedPage,
    recipe: StructuredRecipe,
    *,
    fallback_title: str = "",
) -> ProcessedPage:
    """Apply a validated ``StructuredRecipe`` to ``page``, returning a new ``ProcessedPage``."""
    blocks = structured_recipe_to_blocks(recipe, page.blocks)
    title = _clean_text(recipe.title) or _clean_text(fallback_title) or page.title or ""
    markdown = render_structured_markdown(recipe, title or "Untitled recipe")
    return ProcessedPage(
        page_number=page.page_number,
        page_count=page.page_count,
        markdown=markdown,
        blocks=blocks,
        display_jpeg=page.display_jpeg,
        title=title or None,
    )


def structure_page_with_llm(
    agent: RecipeStructurerAgent,
    page: ProcessedPage,
    *,
    source_filename: str = "",
    fallback_title: str = "",
) -> ProcessedPage:
    """Structure one ``ProcessedPage`` via the PydanticAI agent."""
    if not page.blocks:
        return page
    started = time.perf_counter()
    structured = request_structured_recipe(
        agent,
        page.blocks,
        source_filename=source_filename,
        page_number=page.page_number,
        page_count=page.page_count,
        existing_title=fallback_title or (page.title or ""),
    )
    result = structured_recipe_to_page(
        page,
        structured,
        fallback_title=fallback_title,
    )
    logger.info(
        "Structured %s (page %d/%d) into %d block(s) in %.2fs",
        source_filename or "recipe",
        page.page_number,
        page.page_count,
        len(result.blocks),
        time.perf_counter() - started,
    )
    return result


def structure_pages_best_effort(
    pages: Sequence[ProcessedPage],
    *,
    agent: RecipeStructurerAgent | None,
    source_filename: str = "",
) -> list[ProcessedPage]:
    """Structure pages with the agent, falling back to raw OCR per page on error."""
    if agent is None:
        return list(pages)

    structured_pages: list[ProcessedPage] = []
    for page in pages:
        try:
            structured_pages.append(
                structure_page_with_llm(
                    agent,
                    page,
                    source_filename=source_filename,
                )
            )
        except Exception as exc:  # noqa: BLE001 - never drop a recipe on LLM failure
            logger.warning(
                "LLM structuring failed for %s (page %d/%d); keeping raw OCR output: %s",
                source_filename or "recipe",
                page.page_number,
                page.page_count,
                exc,
            )
            structured_pages.append(page)
    return structured_pages
