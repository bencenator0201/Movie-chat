from __future__ import annotations
import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()
load_dotenv("app/.env")


@dataclass(frozen=True)
class Settings:
    db_path: str
    model_id: str
    max_results: int
    max_new_tokens: int
    temperature: float
    openai_api_key: str | None
    openai_base_url: str | None
    openai_timeout: float


def _strip_wrapping_quotes(text: str) -> str:
    value = text.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1].strip()
    return value


def _get_str_env(name: str, default: str) -> str:
    raw = os.getenv(name)
    if raw is None:
        return default
    value = _strip_wrapping_quotes(raw)
    return value or default


def _get_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _get_float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _get_optional_env(name: str) -> str | None:
    raw = os.getenv(name)
    if raw is None:
        return None
    text = _strip_wrapping_quotes(raw)
    if not text:
        return None
    return text or None


def get_settings() -> Settings:
    return Settings(
        db_path=_get_str_env("DB_PATH", "tmdb.sqlite3"),
        model_id=_get_str_env("MODEL_ID", "gpt-4o-mini"),
        max_results=_get_int_env("MAX_RESULTS", 5),
        max_new_tokens=_get_int_env("MAX_NEW_TOKENS", 220),
        temperature=_get_float_env("TEMPERATURE", 0.2),
        openai_api_key=_get_optional_env("OPENAI_API_KEY"),
        openai_base_url=_get_optional_env("OPENAI_BASE_URL"),
        openai_timeout=_get_float_env("OPENAI_TIMEOUT", 60.0),
    )
