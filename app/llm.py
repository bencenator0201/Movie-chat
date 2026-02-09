from __future__ import annotations

"""LLM response generation via OpenAI Chat Completions."""

import logging
from typing import Any

import httpx


LOGGER = logging.getLogger("movie_chat.llm")
OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"


class OpenAIResponder:
    def __init__(
        self,
        model_id: str,
        api_key: str | None,
        max_new_tokens: int = 220,
        temperature: float = 0.2,
        base_url: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.model_id = model_id
        self.api_key = (api_key or "").strip()
        self.max_new_tokens = max_new_tokens
        self.temperature = temperature
        self.base_url = (base_url or "").strip() or OPENAI_DEFAULT_BASE_URL
        self.timeout = timeout
        self._client: httpx.Client | None = None
        self._load_error: str | None = None

    @property
    def load_error(self) -> str | None:
        return self._load_error

    def _ensure_client(self) -> None:
        if self._client is not None or self._load_error is not None:
            return

        if not self.api_key:
            self._load_error = "OPENAI_API_KEY is missing."
            return

        try:
            self._client = httpx.Client(timeout=self.timeout)
        except Exception as exc:  # pragma: no cover - dependency/runtime dependent
            self._load_error = str(exc)
            LOGGER.exception("Failed to initialize OpenAI client: %s", exc)

    @staticmethod
    def _build_movie_context(movies: list[dict[str, Any]]) -> str:
        if not movies:
            return "No matching movies found."

        lines: list[str] = []
        for idx, movie in enumerate(movies, start=1):
            genres = ", ".join(movie.get("genres") or [])
            rating = movie.get("avg_rating")
            rating_text = f"{rating:.1f}" if isinstance(rating, (int, float)) else "n/a"
            line = (
                f"{idx}. {movie.get('title')} ({movie.get('year')}) | "
                f"Genres: {genres or 'n/a'} | Rating: {rating_text} | "
                f"Director: {movie.get('director') or 'n/a'}"
            )
            lines.append(line)
        return "\n".join(lines)

    def _fallback_response(self, user_query: str, intent: str, movies: list[dict[str, Any]]) -> str:
        if not movies:
            return (
                "I could not find a matching movie in the local database. "
                "Try adding a year or a different title."
            )

        if intent == "movie_info":
            movie = movies[0]
            cast_text = movie.get("cast_names") or "n/a"
            genres = ", ".join(movie.get("genres") or []) or "n/a"
            return (
                f"{movie.get('title')} ({movie.get('year')}) is a {genres} movie directed by "
                f"{movie.get('director') or 'unknown director'}. "
                f"Cast: {cast_text}. "
                f"Rating: {movie.get('avg_rating') or 'n/a'} based on "
                f"{movie.get('vote_count') or 0} votes. "
                f"Overview: {movie.get('overview') or 'No overview available.'}"
            )

        picks = [f"{m.get('title')} ({m.get('year')})" for m in movies[:5]]
        return "You might like: " + ", ".join(picks) + "."

    @staticmethod
    def _extract_text_from_openai_payload(payload: Any) -> str:
        if not isinstance(payload, dict):
            return ""

        output_text = payload.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text.strip()

        choices = payload.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message", {})
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip()
            if isinstance(content, list):
                parts: list[str] = []
                for item in content:
                    if isinstance(item, dict):
                        text = item.get("text")
                        if isinstance(text, str) and text.strip():
                            parts.append(text.strip())
                if parts:
                    return "\n".join(parts)
        return ""

    def generate_answer(self, user_query: str, intent: str, movies: list[dict[str, Any]]) -> str:
        self._ensure_client()
        if self._client is None:
            return self._fallback_response(user_query, intent, movies)

        context = self._build_movie_context(movies)
        system_prompt = (
            "You are a movie assistant.\n"
            "Use only the retrieved movie data below.\n"
            "If data is missing, explicitly say so.\n\n"
        )
        user_prompt = (
            f"User query: {user_query}\n"
            f"Intent: {intent}\n"
            f"Retrieved movies:\n{context}\n\n"
            "Write a concise conversational answer in English."
        )

        try:
            url = self.base_url.rstrip("/") + "/chat/completions"
            payload = {
                "model": self.model_id,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": self.temperature,
                "max_tokens": self.max_new_tokens,
            }
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            response = self._client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            text = self._extract_text_from_openai_payload(response.json())
            if text:
                self._load_error = None
                return text
            self._load_error = "OpenAI response had no text output."
        except Exception as exc:  # pragma: no cover - runtime dependent
            if isinstance(exc, httpx.HTTPStatusError):
                details = exc.response.text[:500]
                self._load_error = f"{exc} | response={details}"
            else:
                self._load_error = str(exc)
            LOGGER.exception("OpenAI generation failed: %s", exc)

        return self._fallback_response(user_query, intent, movies)
