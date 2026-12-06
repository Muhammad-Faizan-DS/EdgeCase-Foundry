"""End-to-end orchestration: description -> validated GenerationReport."""

from __future__ import annotations

from .models import GenerationReport, GenerationSettings
from .providers import ProviderConfig, ProviderError, generate
from .validation import finalize

MIN_DESCRIPTION_CHARS = 30
MAX_DESCRIPTION_CHARS = 8000


def validate_description(description: str) -> str:
    text = (description or "").strip()
    if len(text) < MIN_DESCRIPTION_CHARS:
        raise ProviderError(
            f"Please describe the system in more detail (at least {MIN_DESCRIPTION_CHARS} characters): "
            "what it does, who uses it and how."
        )
    if len(text) > MAX_DESCRIPTION_CHARS:
        raise ProviderError(f"Description is too long ({len(text)} chars); keep it under {MAX_DESCRIPTION_CHARS}.")
    return text


def run(description: str, settings: GenerationSettings, cfg: ProviderConfig) -> GenerationReport:
    text = validate_description(description)
    settings = settings.model_copy(update={"provider": cfg.provider, "model": cfg.resolved_model()})
    gen, warnings = generate(text, settings, cfg)
    cases, more = finalize(gen, settings.num_cases)
    return GenerationReport(
        description=text, analysis=gen.analysis, test_cases=cases, settings=settings, warnings=warnings + more
    )
