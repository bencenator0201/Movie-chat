from __future__ import annotations
from pydantic import BaseModel, Field

#fastapi stuff
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    limit: int | None = Field(default=None, ge=1, le=20)


class MovieMatch(BaseModel):
    id: int
    title: str
    year: int | None
    genres: list[str]
    avg_rating: float | None
    director: str | None


class ChatResponse(BaseModel):
    intent: str
    answer: str
    matches: list[MovieMatch]
    model_id: str
    llm_load_error: str | None = None

