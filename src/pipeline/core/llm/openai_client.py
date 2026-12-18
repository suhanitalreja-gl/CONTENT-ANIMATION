"""OpenAI calls: deep research (Responses API + web search) and plain/structured generation."""

from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel

from pipeline.core.config import require_key
from pipeline.core.cost import estimate_cost
from pipeline.core.llm.types import LLMResult

M = TypeVar("M", bound=BaseModel)

LONG_TIMEOUT = 3600  # deep research calls can run for many minutes


def _client() -> OpenAI:
    return OpenAI(api_key=require_key("OPENAI_API_KEY"), timeout=LONG_TIMEOUT, max_retries=0)


def _count_searches(response) -> int:
    return sum(1 for item in (response.output or []) if getattr(item, "type", "") == "web_search_call")


def research(prompt: str, settings: dict, config: dict) -> LLMResult:
    """One research call. Spend is bounded by max_tool_calls and max_output_tokens."""
    model = settings["model"]
    response = _client().responses.create(
        model=model,
        input=prompt,
        tools=[{"type": "web_search"}],
        max_tool_calls=settings.get("max_tool_calls", 20),
        max_output_tokens=settings.get("max_output_tokens", 20000),
        reasoning={"effort": settings.get("reasoning_effort", "medium")},
    )
    usage = response.usage
    searches = _count_searches(response)
    return LLMResult(
        text=response.output_text or "",
        model=model,
        input_tokens=usage.input_tokens if usage else 0,
        output_tokens=usage.output_tokens if usage else 0,
        searches=searches,
        cost_usd=estimate_cost(
            config, model, usage.input_tokens if usage else 0, usage.output_tokens if usage else 0, searches
        ),
        stop_reason=getattr(response, "status", None),
    )


def generate(prompt: str, model: str, config: dict, *, system: str | None = None) -> LLMResult:
    response = _client().responses.create(model=model, input=prompt, instructions=system)
    usage = response.usage
    return LLMResult(
        text=response.output_text or "",
        model=model,
        input_tokens=usage.input_tokens if usage else 0,
        output_tokens=usage.output_tokens if usage else 0,
        cost_usd=estimate_cost(config, model, usage.input_tokens, usage.output_tokens) if usage else None,
    )


def generate_structured(
    prompt: str, model: str, schema: type[M], config: dict, *, system: str | None = None
) -> tuple[M, LLMResult]:
    response = _client().responses.parse(model=model, input=prompt, instructions=system, text_format=schema)
    parsed = response.output_parsed
    if parsed is None:
        raise ValueError(f"{model} returned no parseable {schema.__name__}")
    usage = response.usage
    meta = LLMResult(
        text=response.output_text or "",
        model=model,
        input_tokens=usage.input_tokens if usage else 0,
        output_tokens=usage.output_tokens if usage else 0,
        cost_usd=estimate_cost(config, model, usage.input_tokens, usage.output_tokens) if usage else None,
    )
    return parsed, meta
