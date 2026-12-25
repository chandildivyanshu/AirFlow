import re
from dataclasses import dataclass, field
from typing import Any, Literal

ProviderName = Literal[
    "deepseek", "openai", "anthropic", "gemini", "groq", "mistral", "openrouter", "xai"
]
DEFAULT_PROVIDER: ProviderName = "deepseek"
DEFAULT_MODEL = "deepseek-flash"


@dataclass(frozen=True)
class ProviderSpec:
    name: ProviderName
    label: str
    env_var: str
    suggested_models: tuple[str, ...]
    api_base: str
    model_options: dict[str, dict[str, Any]] = field(default_factory=dict)


PROVIDERS: dict[str, ProviderSpec] = {
    spec.name: spec
    for spec in (
        ProviderSpec(
            "deepseek",
            "DeepSeek",
            "DEEPSEEK_API_KEY",
            ("deepseek-flash", "deepseek-v4-pro"),
            "https://api.deepseek.com",
            {"deepseek-flash": {"extra_body": {"thinking": {"type": "disabled"}}}},
        ),
        ProviderSpec(
            "openai",
            "OpenAI",
            "OPENAI_API_KEY",
            ("gpt-5-mini", "gpt-5"),
            "https://api.openai.com/v1",
        ),
        ProviderSpec(
            "anthropic",
            "Anthropic",
            "ANTHROPIC_API_KEY",
            ("claude-sonnet-4-5", "claude-haiku-4-5"),
            "https://api.anthropic.com",
        ),
        ProviderSpec(
            "gemini",
            "Google Gemini",
            "GEMINI_API_KEY",
            ("gemini-2.5-flash", "gemini-2.5-pro"),
            "https://generativelanguage.googleapis.com/v1beta",
        ),
        ProviderSpec(
            "groq",
            "Groq",
            "GROQ_API_KEY",
            ("llama-3.3-70b-versatile",),
            "https://api.groq.com/openai/v1",
        ),
        ProviderSpec(
            "mistral",
            "Mistral",
            "MISTRAL_API_KEY",
            ("mistral-small-latest",),
            "https://api.mistral.ai/v1",
        ),
        ProviderSpec(
            "openrouter",
            "OpenRouter",
            "OPENROUTER_API_KEY",
            ("anthropic/claude-sonnet-4.5", "openai/gpt-5-mini"),
            "https://openrouter.ai/api/v1",
        ),
        ProviderSpec(
            "xai", "xAI", "XAI_API_KEY", ("grok-4-fast-non-reasoning",), "https://api.x.ai/v1"
        ),
    )
}

_MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,159}")
_ROUTER_ID = re.compile(r"[a-z0-9][a-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*(?::[a-z0-9-]+)?")


def validate_model(provider: str, model: str) -> str:
    """Validate a provider-local identifier without allowing endpoints or routing prefixes."""
    if provider not in PROVIDERS:
        raise ValueError("Unsupported model provider.")
    pattern = _ROUTER_ID if provider == "openrouter" else _MODEL_ID
    if (
        not isinstance(model, str)
        or len(model) > 160
        or ".." in model
        or model.rsplit("/", 1)[-1].split(":", 1)[0].lower() == "demo"
        or not pattern.fullmatch(model)
    ):
        raise ValueError("Invalid model ID for the selected provider.")
    return model
