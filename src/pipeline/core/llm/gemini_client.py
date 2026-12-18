"""Gemini research call with Google Search grounding."""

from google import genai
from google.genai import types

from pipeline.core.config import require_key
from pipeline.core.cost import estimate_cost
from pipeline.core.llm.types import LLMResult


def _count_searches(response) -> int:
    total = 0
    for cand in response.candidates or []:
        meta = getattr(cand, "grounding_metadata", None)
        total += len(getattr(meta, "web_search_queries", None) or [])
    return total


def research(prompt: str, settings: dict, config: dict) -> LLMResult:
    """One research call. Gemini grounding has no search-count limit, so only output is capped."""
    model = settings["model"]
    client = genai.Client(api_key=require_key("GEMINI_API_KEY"))
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            max_output_tokens=settings.get("max_output_tokens", 20000),
        ),
    )
    usage = response.usage_metadata
    in_tok = (usage.prompt_token_count or 0) if usage else 0
    out_tok = ((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)) if usage else 0
    searches = _count_searches(response)
    finish = None
    if response.candidates:
        finish = str(response.candidates[0].finish_reason)
    return LLMResult(
        text=response.text or "",
        model=model,
        input_tokens=in_tok,
        output_tokens=out_tok,
        searches=searches,
        cost_usd=estimate_cost(config, model, in_tok, out_tok, searches),
        stop_reason=finish,
    )
