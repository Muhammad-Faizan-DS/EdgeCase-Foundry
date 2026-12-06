"""End-to-end orchestration: description -> validated GenerationReport."""

from __future__ import annotations

from .models import GenerationReport, GenerationSettings
from .providers import ProviderConfig, ProviderError, generate
from .validation import finalize, is_duplicate

MIN_DESCRIPTION_CHARS = 30
MAX_DESCRIPTION_CHARS = 8000
TOP_UP_THRESHOLD = 2  # ask for more cases when at least this many are missing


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
    missing = settings.num_cases - len(cases)
    if missing >= TOP_UP_THRESHOLD and cfg.provider != "demo":
        # Models often return fewer items than asked; request the rest once, excluding what we have.
        try:
            extra, extra_warnings = generate(
                text, settings.model_copy(update={"num_cases": missing}), cfg, exclude=[c.title for c in cases]
            )
            gen = gen.model_copy(update={"test_cases": [*gen.test_cases, *extra.test_cases]})
            cases, more = finalize(gen, settings.num_cases)
            warnings += [f"Model returned {settings.num_cases - missing} of {settings.num_cases} cases; "
                         f"requested {missing} more."] + extra_warnings
        except ProviderError as exc:
            warnings.append(f"Model returned only {len(cases)} cases; follow-up request failed ({exc}).")
    if len(cases) < settings.num_cases:
        more.append(f"Generated {len(cases)} of {settings.num_cases} requested cases.")
    return GenerationReport(
        description=text, analysis=gen.analysis, test_cases=cases, settings=settings, warnings=warnings + more
    )


def extend_report(
    report: GenerationReport, categories: list, num_cases: int, cfg: ProviderConfig
) -> tuple[GenerationReport, int]:
    """Generate extra cases (e.g. for uncovered categories) and append them to an existing report.

    Existing cases keep their IDs, status and notes; new cases get the next free IDs.
    Returns the updated report and how many cases were added.
    """
    settings = report.settings.model_copy(update={"categories": list(categories), "num_cases": num_cases})
    existing = report.test_cases
    # The offline generator is deterministic, so ask for more and rely on de-duplication.
    ask = settings if cfg.provider != "demo" else settings.model_copy(update={"num_cases": num_cases + len(existing)})
    gen, warnings = generate(report.description, ask, cfg, exclude=[c.title for c in existing])
    fresh = [c for c in gen.test_cases if not any(is_duplicate(c, e) for e in existing)]
    if categories:
        allowed = set(categories)
        fresh = [c for c in fresh if c.category in allowed]
    new_cases, _ = finalize(gen.model_copy(update={"test_cases": fresh}), num_cases)
    start = max((int(c.id.split("-")[-1]) for c in existing if c.id.split("-")[-1].isdigit()), default=0)
    for i, tc in enumerate(new_cases, start=start + 1):
        tc.id = f"TC-{i:03d}"
    added = len(new_cases)
    note = [f"Added {added} case(s) for: {', '.join(getattr(c, 'value', str(c)) for c in categories)}."] if added else []
    updated = report.model_copy(update={"test_cases": [*existing, *new_cases],
                                        "warnings": [*report.warnings, *warnings, *note]})
    return updated, added
