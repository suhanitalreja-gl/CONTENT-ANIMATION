"""Provider registry. Nodes look providers up here, so tests can swap them out."""

from pipeline.core.llm import claude_client, gemini_client, openai_client

RESEARCH_PROVIDERS = {
    "openai": openai_client.research,
    "gemini": gemini_client.research,
    "claude": claude_client.research,
}

generate = openai_client.generate
generate_structured = openai_client.generate_structured
