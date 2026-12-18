"""Claude research call: Opus with the server-side web search tool.

The Claude API has no single deep-research endpoint, so research is one request with
web search enabled. The server runs the search loop; when it pauses (`pause_turn`) we
send the conversation back unchanged so it resumes. Spend is bounded by the search
tool's `max_uses`, `max_tokens` and the number of resumes.
"""

import anthropic

from pipeline.core.config import require_key
from pipeline.core.cost import estimate_cost
from pipeline.core.llm.types import LLMResult

WEB_SEARCH_TOOL = "web_search_20260318"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def research(prompt: str, settings: dict, config: dict) -> LLMResult:
    model = settings["model"]
    client = anthropic.Anthropic(api_key=require_key("ANTHROPIC_API_KEY"), max_retries=0)
    tools = [{"type": WEB_SEARCH_TOOL, "name": "web_search", "max_uses": settings.get("max_searches", 20)}]
    messages: list[dict] = [{"role": "user", "content": prompt}]
    in_tok = out_tok = searches = 0
    container_id = None
    response = None

    for _ in range(settings.get("max_pause_resumes", 5) + 1):
        extra = {"container": container_id} if container_id else {}
        with client.beta.messages.stream(
            model=model,
            max_tokens=settings.get("max_output_tokens", 20000),
            thinking={"type": "adaptive"},
            output_config={"effort": settings.get("effort", "medium")},
            betas=[FALLBACK_BETA],
            fallbacks="default",  # on a policy refusal the API retries on a fallback model
            tools=tools,
            messages=messages,
            **extra,
        ) as stream:
            response = stream.get_final_message()

        usage = response.usage
        in_tok += usage.input_tokens or 0
        out_tok += usage.output_tokens or 0
        if usage.server_tool_use:
            searches += usage.server_tool_use.web_search_requests or 0
        if getattr(response, "container", None):
            container_id = response.container.id

        if response.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": response.content})

    assert response is not None
    if response.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined the research request: {response.stop_details}")

    text = "".join(block.text for block in response.content if block.type == "text")
    return LLMResult(
        text=text,
        model=model,
        input_tokens=in_tok,
        output_tokens=out_tok,
        searches=searches,
        cost_usd=estimate_cost(config, model, in_tok, out_tok, searches),
        stop_reason=response.stop_reason,
    )
