from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException

from app.config import Settings, get_settings
from app.llm import OpenAIResponder
from app.logging_setup import setup_logging
from app.query_parser import ParsedQuery, parse_query
from app.retriever import MovieRepository
from app.schemas import ChatRequest, ChatResponse, MovieMatch


LOGGER = logging.getLogger("movie_chat.api")


def _to_match(movie: dict[str, Any]) -> MovieMatch:
    rating = movie.get("avg_rating")
    return MovieMatch(
        id=int(movie["id"]),
        title=str(movie["title"]),
        year=movie.get("year"),
        genres=list(movie.get("genres") or []),
        avg_rating=float(rating) if isinstance(rating, (float, int)) else None,
        director=movie.get("director"),
    )


def _retrieve_movies(
    repository: MovieRepository,
    parsed: ParsedQuery,
    user_message: str,
    limit: int,
) -> list[dict[str, Any]]:
    if parsed.intent == "recommend":
        return repository.get_recommendations(
            genres=parsed.genres,
            year=parsed.year,
            min_rating=parsed.min_rating,
            limit=limit,
        )

    if parsed.intent == "movie_info":
        if parsed.title:
            movie = repository.get_movie_details(parsed.title)
            return [movie] if movie else []
        return repository.search_movies(user_message, limit=limit)

    title_guess = parsed.title or user_message
    return repository.search_movies(title_guess, limit=limit)


def create_app(settings: Settings | None = None) -> FastAPI:
    log_path = setup_logging()
    LOGGER.info("Logging to file: %s", log_path)

    app = FastAPI(title="Movie Conversational API", version="0.1.0")

    app_settings = settings or get_settings()
    repository = MovieRepository(app_settings.db_path)
    responder = OpenAIResponder(
        model_id=app_settings.model_id,
        api_key=app_settings.openai_api_key,
        max_new_tokens=app_settings.max_new_tokens,
        temperature=app_settings.temperature,
        base_url=app_settings.openai_base_url,
        timeout=app_settings.openai_timeout,
    )

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "db_path": app_settings.db_path,
            "model_id": app_settings.model_id,
            "llm_provider": "openai",
            "openai_api_key_configured": bool(app_settings.openai_api_key),
        }

    @app.get("/movies/search")
    def search_movies(query: str, limit: int = 5) -> dict[str, Any]:
        if not query.strip():
            raise HTTPException(status_code=400, detail="query must not be empty")
        safe_limit = max(1, min(limit, 20))
        matches = repository.search_movies(query, limit=safe_limit)
        return {"query": query, "matches": [_to_match(item).model_dump() for item in matches]}

    @app.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        message = request.message.strip()
        parsed = parse_query(message)
        limit = request.limit or app_settings.max_results

        try:
            matches = _retrieve_movies(repository, parsed, message, limit)
        except Exception as exc:
            LOGGER.exception("Retrieval failure: %s", exc)
            raise HTTPException(status_code=500, detail="Movie retrieval failed") from exc

        answer = responder.generate_answer(
            user_query=message,
            intent=parsed.intent,
            movies=matches,
        )

        return ChatResponse(
            intent=parsed.intent,
            answer=answer,
            matches=[_to_match(item) for item in matches],
            model_id=app_settings.model_id,
            llm_load_error=responder.load_error,
        )

    return app


app = create_app()
