import importlib
import math
import os
from functools import lru_cache
from typing import Any

from app.providers import PROVIDERS, validate_model

MAX_OUTPUT_TOKENS = 1024
MODEL_TIMEOUT_SECONDS = 30


class CompletionError(Exception):
    """A sanitized provider error safe to show in a run."""


@lru_cache
def _litellm() -> Any:
    # The bundled price map keeps startup and cost estimates offline and reproducible.
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    os.environ["LITELLM_LOCAL_ANTHROPIC_BETA_HEADERS"] = "True"
    os.environ["LITELLM_TELEMETRY"] = "False"
    library = importlib.import_module("litellm")
    library.suppress_debug_info = True
    library.turn_off_message_logging = True
    return library


def _count(value: object) -> bool:
    return type(value) is int and value >= 0


def complete(
    provider: str, model: str, api_key: str, instructions: str, prompt: str
) -> tuple[str, dict[str, Any]]:
    """Make one bounded request to the selected, trusted provider endpoint."""
    try:
        validate_model(provider, model)
        spec = PROVIDERS[provider]
        library = _litellm()
        routed_model = f"{provider}/{model}"
        _, routed_provider, _, _ = library.get_llm_provider(
            model=routed_model, custom_llm_provider=provider, api_base=spec.api_base
        )
        if routed_provider != provider:
            raise CompletionError("The selected model could not be routed safely.")
        options = spec.model_options.get(model, {})
        response = library.completion(
            model=routed_model,
            custom_llm_provider=provider,
            api_base=spec.api_base,
            api_key=api_key,
            messages=[
                {"role": "system", "content": instructions},
                {"role": "user", "content": prompt},
            ],
            max_tokens=MAX_OUTPUT_TOKENS,
            timeout=MODEL_TIMEOUT_SECONDS,
            num_retries=0,
            max_retries=0,
            **options,
        )
        output = response.choices[0].message.content
        if not isinstance(output, str):
            raise CompletionError("The model returned an unsupported response.")
        raw = response.usage
        raw = raw.model_dump() if hasattr(raw, "model_dump") else (raw or {})
        usage: dict[str, Any] = {}
        for source, target in (
            ("prompt_tokens", "input_tokens"),
            ("completion_tokens", "output_tokens"),
            ("total_tokens", "total_tokens"),
            ("prompt_cache_hit_tokens", "prompt_cache_hit_tokens"),
            ("prompt_cache_miss_tokens", "prompt_cache_miss_tokens"),
        ):
            if _count(raw.get(source)):
                usage[target] = raw[source]
        details = raw.get("prompt_tokens_details") or {}
        if isinstance(details, dict) and _count(details.get("cached_tokens")):
            usage["cache_read_tokens"] = details["cached_tokens"]
        if isinstance(details, dict) and _count(details.get("cache_creation_tokens")):
            usage["cache_creation_tokens"] = details["cache_creation_tokens"]
        cost = (getattr(response, "_hidden_params", None) or {}).get("response_cost")
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            if math.isfinite(cost) and cost > 0:
                usage["cost_usd"] = cost
                usage["cost_estimated"] = True
        return output, usage
    except CompletionError:
        raise
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        if status in (401, 403):
            message = "The provider rejected the credential. Check the provider key."
        elif status == 429:
            message = "The provider rate limit was reached. Try again later."
        elif status == 404:
            message = "The provider could not find the selected model."
        elif status in (400, 422):
            message = "The provider rejected the model or request. Check the model ID."
        else:
            message = "The model request failed or timed out."
        raise CompletionError(message) from None
