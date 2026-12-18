from pydantic import BaseModel


class LLMResult(BaseModel):
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    searches: int = 0
    cost_usd: float | None = None
    stop_reason: str | None = None
