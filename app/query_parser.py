from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Literal


IntentType = Literal["recommend", "movie_info", "unknown"]

KNOWN_GENRES = (
    "action",
    "adventure",
    "animation",
    "comedy",
    "crime",
    "documentary",
    "drama",
    "family",
    "fantasy",
    "foreign",
    "history",
    "horror",
    "music",
    "mystery",
    "romance",
    "science fiction",
    "tv movie",
    "thriller",
    "war",
    "western",
)

GENRE_ALIASES = {
    "scifi": "science fiction",
    "sci-fi": "science fiction",
}

RECOMMEND_KEYWORDS = (
    "recommend",
    "suggest",
    "good movie",
    "best movie",
    "watch",
    "similar",
)

INFO_KEYWORDS = (
    "tell me about",
    "who directed",
    "cast of",
    "plot of",
    "what is",
    "details about",
)


@dataclass(frozen=True)
class ParsedQuery:
    raw_query: str
    intent: IntentType
    title: str | None
    genres: list[str]
    year: int | None
    min_rating: float | None


def _extract_title(query: str) -> str | None:
    stripped = query.strip()
    quoted = re.search(r'"([^"]+)"|\'([^\']+)\'', stripped)
    if quoted:
        return (quoted.group(1) or quoted.group(2) or "").strip() or None

    patterns = (
        r"(?:tell me about|details about|plot of|who directed|cast of)\s+(.+)$",
        r"about\s+(.+)$",
    )
    for pattern in patterns:
        match = re.search(pattern, stripped, flags=re.IGNORECASE)
        if not match:
            continue
        candidate = match.group(1).strip(" ?.!")
        if candidate:
            return candidate
    return None


def _extract_year(query_lower: str) -> int | None:
    match = re.search(r"\b(19\d{2}|20\d{2})\b", query_lower)
    if not match:
        return None
    return int(match.group(1))


def _extract_rating(query_lower: str) -> float | None:
    patterns = (
        r"(?:rating|rated)\s*(?:above|over|>=|at least)\s*([0-9]+(?:\.[0-9])?)",
        r"([0-9]+(?:\.[0-9])?)\s*\+\s*rating",
        r"([0-9]+(?:\.[0-9])?)\s*or higher",
    )
    for pattern in patterns:
        match = re.search(pattern, query_lower)
        if not match:
            continue
        value = float(match.group(1))
        return min(max(value, 0.0), 10.0)
    return None


def _extract_genres(query_lower: str) -> list[str]:
    found_genres: list[str] = []
    seen: set[str] = set()

    for genre in KNOWN_GENRES:
        if genre in query_lower and genre not in seen:
            found_genres.append(genre)
            seen.add(genre)

    for alias, canonical in GENRE_ALIASES.items():
        if alias in query_lower and canonical not in seen:
            found_genres.append(canonical)
            seen.add(canonical)

    return found_genres


def _detect_intent(query_lower: str, title: str | None) -> IntentType:
    if any(keyword in query_lower for keyword in RECOMMEND_KEYWORDS):
        return "recommend"
    if any(keyword in query_lower for keyword in INFO_KEYWORDS):
        return "movie_info"
    if title:
        return "movie_info"
    return "unknown"


def parse_query(query: str) -> ParsedQuery:
    cleaned = query.strip()
    query_lower = cleaned.lower()
    title = _extract_title(cleaned)
    intent = _detect_intent(query_lower, title)
    return ParsedQuery(
        raw_query=cleaned,
        intent=intent,
        title=title,
        genres=_extract_genres(query_lower),
        year=_extract_year(query_lower),
        min_rating=_extract_rating(query_lower),
    )
