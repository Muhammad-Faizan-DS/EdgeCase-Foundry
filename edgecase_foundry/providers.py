"""LLM provider adapters.

Every provider turns (description, settings) into an :class:`LLMGeneration`.
The rest of the pipeline (validation, de-duplication, risk scoring) is shared.

Providers
---------
demo     Offline rule-based generator - no key, no network (good for demos/tests).
claude   Anthropic Claude via the official SDK with schema-enforced structured output.
gemini   Google Gemini REST API (has a free tier).
groq     Groq OpenAI-compatible API (has a free tier; open-weight models).
openai_compatible  Any OpenAI-compatible endpoint (OpenRouter, LM Studio, vLLM ...).
ollama   A locally running open-source model through Ollama - data never leaves the machine.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable

import requests

from . import prompts
from .demo_generator import generate_demo
from .models import GenerationSettings, LLMGeneration
from .validation import OutputParseError, parse_generation

TIMEOUT = 180
_OUT_OF_SPACE = "The model ran out of output space before finishing. Request fewer test cases and try again."


class ProviderError(RuntimeError):
    """A user-facing error raised by a provider (bad key, network, refusal ...)."""


class InvalidJSONOutput(ProviderError):
    """The provider rejected the model's own output as invalid JSON; carries that output for repair."""

    def __init__(self, failed_generation: str):
        super().__init__("The model produced invalid JSON.")
        self.failed_generation = failed_generation


@dataclass(frozen=True)
class ProviderInfo:
    key: str
    label: str
    default_model: str
    models: list[str] = field(default_factory=list)
    needs_key: bool = True
    key_env: str = ""
    key_help: str = ""
    default_base_url: str = ""
    note: str = ""


PROVIDERS: dict[str, ProviderInfo] = {
    "demo": ProviderInfo(
        "demo", "Demo mode (offline, no API key)", "rule-based", ["rule-based"], needs_key=False,
        note="Template-based generator. Use it to explore the app; connect a real LLM for "
        "system-specific results.",
    ),
    "gemini": ProviderInfo(
        "gemini", "Google Gemini (free tier)", "gemini-2.5-flash",
        ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"],
        key_env="GEMINI_API_KEY", key_help="Free key: https://aistudio.google.com/apikey",
        default_base_url="https://generativelanguage.googleapis.com/v1beta",
    ),
    "groq": ProviderInfo(
        "groq", "Groq (free tier, open models)", "openai/gpt-oss-120b",
        ["openai/gpt-oss-120b"],
        key_env="GROQ_API_KEY", key_help="Free key: https://console.groq.com/keys",
        default_base_url="https://api.groq.com/openai/v1",
    ),
    "ollama": ProviderInfo(
        "ollama", "Ollama (local open-source model)", "llama3.1:8b",
        ["llama3.1:8b", "qwen2.5:7b", "mistral:7b"], needs_key=False,
        default_base_url="http://localhost:11434",
        note="Runs fully on your machine: install Ollama and `ollama pull llama3.1:8b`.",
    ),
    "claude": ProviderInfo(
        "claude", "Anthropic Claude", "claude-opus-5-5",
        ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
        key_env="ANTHROPIC_API_KEY", key_help="Key: https://platform.claude.com (paid API)",
    ),
    "openai_compatible": ProviderInfo(
        "openai_compatible", "Other OpenAI-compatible API", "",
        [], key_env="OPENAI_COMPATIBLE_API_KEY",
        key_help="e.g. OpenRouter, LM Studio, vLLM. Set base URL and model name.",
        default_base_url="https://openrouter.ai/api/v1",
    ),
}


@dataclass
class ProviderConfig:
    provider: str = "demo"
    model: str = ""
    api_key: str = ""
    base_url: str = ""

    def resolved_key(self) -> str:
        info = PROVIDERS[self.provider]
        return self.api_key or (os.getenv(info.key_env, "") if info.key_env else "")

    def resolved_model(self) -> str:
        return self.model or PROVIDERS[self.provider].default_model

    def resolved_base_url(self) -> str:
        return (self.base_url or PROVIDERS[self.provider].default_base_url).rstrip("/")


# --------------------------------------------------------------------------- #
# JSON-mode providers share a "call -> parse -> repair once" loop
# --------------------------------------------------------------------------- #

ChatFn = Callable[[list[dict]], str]


def _json_loop(
    chat: ChatFn, description: str, settings: GenerationSettings, exclude: list[str] | None = None
) -> tuple[LLMGeneration, list[str]]:
    content = prompts.user_prompt(description, settings, exclude) + prompts.json_instructions()
    messages = [{"role": "user", "content": content}]
    reply = chat(messages)
    try:
        return parse_generation(reply)
    except OutputParseError as first_error:
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": prompts.repair_prompt(str(first_error))},
        ]
        reply = chat(messages)
        try:
            gen, warnings = parse_generation(reply)
        except OutputParseError as exc:
            raise ProviderError(f"The model did not return valid JSON after a retry: {exc}") from exc
        return gen, ["First response was malformed; the model corrected it on retry."] + warnings


def _post(url: str, *, headers: dict, payload: dict) -> dict:
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT)
    except requests.ConnectionError as exc:
        raise ProviderError(f"Could not connect to {url.split('/')[2]}. Is the service reachable?") from exc
    except requests.Timeout as exc:
        raise ProviderError("The model took too long to respond. Try fewer test cases.") from exc
    if resp.status_code in (401, 403):
        raise ProviderError("The API key was rejected (HTTP %d). Check the key." % resp.status_code)
    if resp.status_code == 404 and "model" in resp.text.lower():
        raise ProviderError(
            "The selected model is not available (it may have been retired). Pick another model in the sidebar."
        )
    if resp.status_code == 429:
        raise ProviderError("Rate limit / free-tier quota reached (HTTP 429). Wait a minute and retry.")
    if resp.status_code == 400:
        # Groq's JSON mode rejects output that isn't valid JSON (code json_validate_failed) and
        # returns it as failed_generation. Hand it to the repair loop instead of giving up.
        try:
            err = resp.json().get("error", {})
        except ValueError:
            err = {}
        if err.get("code") == "json_validate_failed":
            failed = str(err.get("failed_generation") or "")
            if "max completion tokens" in failed.lower():
                raise ProviderError(_OUT_OF_SPACE)
            raise InvalidJSONOutput(failed)
    if resp.status_code >= 400:
        raise ProviderError(f"Provider returned HTTP {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def _reasoning_model_options(cfg: ProviderConfig) -> dict:
    """Extra request fields for gpt-oss reasoning models on Groq.

    These models spend output tokens on reasoning before writing the answer. With Groq's default
    output cap, a 12-20 case JSON document can be cut off ("max completion tokens reached").
    Low reasoning effort plus a larger cap leaves room for the whole document. Other models may
    reject these fields, so they are only sent to gpt-oss on Groq.
    """
    if cfg.provider == "groq" and "gpt-oss" in cfg.resolved_model():
        return {"reasoning_effort": "low", "max_completion_tokens": 32768}
    return {}


def _openai_chat(cfg: ProviderConfig, settings: GenerationSettings) -> ChatFn:
    url = cfg.resolved_base_url() + "/chat/completions"
    headers = {"Authorization": f"Bearer {cfg.resolved_key()}", "Content-Type": "application/json"}

    def chat(messages: list[dict]) -> str:
        payload = {
            "model": cfg.resolved_model(),
            "messages": [{"role": "system", "content": prompts.system_prompt()}, *messages],
            "temperature": settings.temperature,
            "response_format": {"type": "json_object"},
            **_reasoning_model_options(cfg),
        }
        try:
            data = _post(url, headers=headers, payload=payload)
        except InvalidJSONOutput as exc:
            return exc.failed_generation  # parsed (or repaired) by _json_loop like any bad reply
        try:
            content = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError) as exc:
            raise ProviderError(f"Unexpected response shape: {str(data)[:300]}") from exc
        if _finish_reason(data) == "length":
            raise ProviderError(_OUT_OF_SPACE)
        return content

    return chat


def _finish_reason(data: dict) -> str:
    try:
        return data["choices"][0].get("finish_reason") or ""
    except (KeyError, IndexError, AttributeError):
        return ""


def _gemini_chat(cfg: ProviderConfig, settings: GenerationSettings) -> ChatFn:
    url = f"{cfg.resolved_base_url()}/models/{cfg.resolved_model()}:generateContent"
    headers = {"x-goog-api-key": cfg.resolved_key(), "Content-Type": "application/json"}

    def chat(messages: list[dict]) -> str:
        payload = {
            "systemInstruction": {"parts": [{"text": prompts.system_prompt()}]},
            "contents": [
                {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                for m in messages
            ],
            "generationConfig": {"temperature": settings.temperature, "responseMimeType": "application/json"},
        }
        data = _post(url, headers=headers, payload=payload)
        try:
            return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError) as exc:
            reason = data.get("promptFeedback", {}).get("blockReason") or str(data)[:300]
            raise ProviderError(f"Gemini returned no content ({reason}).") from exc

    return chat


def _ollama_chat(cfg: ProviderConfig, settings: GenerationSettings) -> ChatFn:
    url = cfg.resolved_base_url() + "/api/chat"

    def chat(messages: list[dict]) -> str:
        payload = {
            "model": cfg.resolved_model(),
            "messages": [{"role": "system", "content": prompts.system_prompt()}, *messages],
            "format": LLMGeneration.model_json_schema(),
            "stream": False,
            "options": {"temperature": settings.temperature, "num_ctx": 16384},
        }
        data = _post(url, headers={"Content-Type": "application/json"}, payload=payload)
        return data.get("message", {}).get("content", "")

    return chat


# --------------------------------------------------------------------------- #
# Claude: native structured output via the official SDK
# --------------------------------------------------------------------------- #


def _claude_generate(
    cfg: ProviderConfig, description: str, settings: GenerationSettings, exclude: list[str] | None = None
) -> tuple[LLMGeneration, list[str]]:
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover
        raise ProviderError("Install the Anthropic SDK: pip install anthropic") from exc

    client = anthropic.Anthropic(api_key=cfg.resolved_key() or None)
    try:
        response = client.beta.messages.parse(
            model=cfg.resolved_model(),
            max_tokens=16000,
            system=prompts.system_prompt(),
            messages=[{"role": "user", "content": prompts.user_prompt(description, settings, exclude)}],
            output_format=LLMGeneration,
            # If a safety classifier declines, the server retries on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as exc:
        raise ProviderError("The Anthropic API key was rejected. Check ANTHROPIC_API_KEY.") from exc
    except anthropic.RateLimitError as exc:
        raise ProviderError("Anthropic rate limit reached. Wait a moment and retry.") from exc
    except anthropic.APIStatusError as exc:
        raise ProviderError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise ProviderError("Could not reach the Anthropic API. Check your connection.") from exc

    if response.stop_reason == "refusal":
        raise ProviderError("The model declined this request. Rephrase the system description.")
    if response.stop_reason == "max_tokens":
        raise ProviderError("The response was cut off. Request fewer test cases.")
    if response.parsed_output is None:
        raise ProviderError("Claude returned no structured output.")
    # Re-validate through our lenient models (normalises categories, clamps scores).
    return parse_generation(response.parsed_output.model_dump(mode="json"))


# --------------------------------------------------------------------------- #
# Live model discovery - providers retire models, so ask them what exists now.
# --------------------------------------------------------------------------- #

# Groq/OpenAI-style catalogues also list speech, moderation and agent models that cannot do this task.
_NON_CHAT = ("whisper", "tts", "guard", "playai", "orpheus", "distil", "embed", "compound", "allam")


def _rank(models: list[str], preferred: list[str]) -> list[str]:
    ordered = [m for m in preferred if m in models]
    return ordered + sorted(m for m in models if m not in ordered)


def list_models(cfg: ProviderConfig) -> list[str]:
    """Return models the provider currently serves, or [] if they cannot be listed."""
    info = PROVIDERS[cfg.provider]
    key = cfg.resolved_key()
    try:
        if cfg.provider in ("groq", "openai_compatible") and key:
            resp = requests.get(cfg.resolved_base_url() + "/models",
                                headers={"Authorization": f"Bearer {key}"}, timeout=15)
            resp.raise_for_status()
            ids = [m["id"] for m in resp.json().get("data", []) if m.get("active", True)]
            ids = [i for i in ids if not any(tag in i.lower() for tag in _NON_CHAT)]
        elif cfg.provider == "gemini" and key:
            resp = requests.get(cfg.resolved_base_url() + "/models", headers={"x-goog-api-key": key},
                                params={"pageSize": 200}, timeout=15)
            resp.raise_for_status()
            ids = [m["name"].removeprefix("models/") for m in resp.json().get("models", [])
                   if "generateContent" in m.get("supportedGenerationMethods", [])
                   and m["name"].removeprefix("models/").startswith("gemini")]
        elif cfg.provider == "ollama":
            resp = requests.get(cfg.resolved_base_url() + "/api/tags", timeout=5)
            resp.raise_for_status()
            ids = [m["name"] for m in resp.json().get("models", [])]
        else:
            return []
    except (requests.RequestException, KeyError, ValueError, TypeError):
        return []
    return _rank(ids, info.models)


# --------------------------------------------------------------------------- #


def generate(
    description: str, settings: GenerationSettings, cfg: ProviderConfig, exclude: list[str] | None = None
) -> tuple[LLMGeneration, list[str]]:
    """Generate cases. ``exclude`` lists titles that already exist (used for top-up requests)."""
    if cfg.provider not in PROVIDERS:
        raise ProviderError(f"Unknown provider '{cfg.provider}'.")
    info = PROVIDERS[cfg.provider]
    if info.needs_key and not cfg.resolved_key():
        raise ProviderError(f"{info.label} needs an API key. {info.key_help}")
    if cfg.provider == "openai_compatible" and not cfg.resolved_model():
        raise ProviderError("Enter a model name for the OpenAI-compatible provider.")

    if cfg.provider == "demo":
        return generate_demo(description, settings), []
    if cfg.provider == "claude":
        return _claude_generate(cfg, description, settings, exclude)
    chat_factory = {
        "gemini": _gemini_chat,
        "groq": _openai_chat,
        "openai_compatible": _openai_chat,
        "ollama": _ollama_chat,
    }[cfg.provider]
    return _json_loop(chat_factory(cfg, settings), description, settings, exclude)
