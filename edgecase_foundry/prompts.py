"""Prompt templates for the edge-case generator."""

from __future__ import annotations

import json

from .models import Category, GenerationSettings, LLMGeneration
from .risk import IMPACT_SCALE, LIKELIHOOD_SCALE

SYSTEM_PROMPT = """You are a senior software QA engineer who specialises in finding edge cases: \
the unusual, boundary and failure conditions that ordinary happy-path testing misses.

Given a plain-English description of a software system you will:
1. Analyse it - name the system, summarise it, and list its main functions, actors, \
implicit assumptions and likely failure points.
2. Produce structured test cases for realistic edge cases specific to THIS system. \
Avoid generic filler ("test with empty input") unless you make it concrete for this system \
(which field, which value, what should happen).

Each test case must be independently executable by a manual tester:
- preconditions: the concrete starting state;
- test_steps: 3 to 6 steps, one action each (no numbering) - set up the condition, trigger it, \
and finish with a verification step (e.g. "Check the stored record and the message shown to the user");
- input_data: the exact values or conditions to use;
- expected_result: the PASS condition - what a correctly built system does. Never describe the \
bug or the failure here; the failure belongs in the scenario;
- suggested_improvement: the design or code change that prevents the failure. Do not invent features the description does not imply; if you must assume \
something, say so in the preconditions.

Rate every case with two integers:
LIKELIHOOD (how often this occurs in real use):
{likelihood}
IMPACT (harm if the system mishandles it):
{impact}
Be calibrated: most cases are NOT 5/5. Use the full range."""


def system_prompt() -> str:
    fmt = lambda scale: "\n".join(f"  {k} = {v}" for k, v in scale.items())  # noqa: E731
    return SYSTEM_PROMPT.format(likelihood=fmt(LIKELIHOOD_SCALE), impact=fmt(IMPACT_SCALE))


def user_prompt(description: str, settings: GenerationSettings, exclude: list[str] | None = None) -> str:
    cats = settings.categories or list(Category)
    lines = [
        "<system_description>",
        description.strip(),
        "</system_description>",
        "",
        f"Generate exactly {settings.num_cases} distinct edge-case test cases "
        f"(the test_cases array must contain {settings.num_cases} items).",
        "Spread them across these categories (use the exact names; skip a category only if it "
        "genuinely does not apply): " + ", ".join(c.value for c in cats) + ".",
        "Prioritise cases that are most likely to expose real defects. No two cases may test the same thing.",
    ]
    if exclude:
        lines.append("These cases already exist - do NOT repeat or rephrase them: " + "; ".join(exclude))
    if settings.domain_hint.strip():
        lines.append(f"Additional context from the user: {settings.domain_hint.strip()}")
    return "\n".join(lines)


def json_instructions() -> str:
    """Appended for providers without native structured output."""
    schema = LLMGeneration.model_json_schema()
    return (
        "\n\nRespond with ONLY a single JSON object (no markdown, no commentary) that matches this "
        "JSON Schema. `category` must be one of: "
        + ", ".join(f'"{c.value}"' for c in Category)
        + ". `likelihood` and `impact` are integers 1-5.\n"
        + json.dumps(schema, separators=(",", ":"))
    )


def repair_prompt(error: str) -> str:
    return (
        f"Your previous reply could not be used: {error}\n"
        "Reply again with ONLY the corrected JSON object matching the schema."
    )
