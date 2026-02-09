#!/usr/bin/env python3
"""Load TMDB 5000 CSV data into a local SQLite database."""

from __future__ import annotations

import argparse
import ast
import csv
import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from app.logging_setup import setup_logging


LOGGER = logging.getLogger("tmdb_loader")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create schema and load TMDB 5000 datasets into SQLite."
    )
    parser.add_argument("--db", default="tmdb.sqlite3", help="Path to SQLite database file.")
    parser.add_argument(
        "--schema",
        default="schema.sql",
        help="Path to SQL schema file.",
    )
    parser.add_argument(
        "--movies-csv",
        default="data/tmdb_5000_movies.csv",
        help="Path to tmdb_5000_movies.csv",
    )
    parser.add_argument(
        "--credits-csv",
        default="data/tmdb_5000_credits.csv",
        help="Path to tmdb_5000_credits.csv",
    )
    parser.add_argument(
        "--keep-existing",
        action="store_true",
        help="Do not clear existing rows before importing.",
    )
    parser.add_argument(
        "--journal-mode",
        default="OFF",
        choices=["DELETE", "TRUNCATE", "PERSIST", "MEMORY", "WAL", "OFF"],
        help="SQLite journal mode used during import.",
    )
    return parser.parse_args()


def parse_jsonish_list(raw_value: str | None) -> list[dict[str, Any]]:
    if not raw_value:
        return []
    text = raw_value.strip()
    if not text:
        return []

    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(text)
            if isinstance(parsed, list):
                return [item for item in parsed if isinstance(item, dict)]
        except (ValueError, SyntaxError):
            continue
    return []


def parse_year(release_date: str | None) -> int | None:
    if not release_date:
        return None
    prefix = release_date[:4]
    return int(prefix) if prefix.isdigit() else None


def load_schema(conn: sqlite3.Connection, schema_path: Path) -> None:
    schema_sql = schema_path.read_text(encoding="utf-8")
    conn.executescript(schema_sql)


def reset_tables(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM movie_genres")
    conn.execute("DELETE FROM ratings")
    conn.execute("DELETE FROM genres")
    conn.execute("DELETE FROM movies")


def load_credits(credits_csv_path: Path) -> dict[int, dict[str, Any]]:
    credits_by_movie_id: dict[int, dict[str, Any]] = {}
    with credits_csv_path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            raw_movie_id = row.get("movie_id")
            if not raw_movie_id or not raw_movie_id.isdigit():
                continue

            movie_id = int(raw_movie_id)
            cast_entries = parse_jsonish_list(row.get("cast"))
            crew_entries = parse_jsonish_list(row.get("crew"))

            cast_names = [
                entry.get("name", "").strip()
                for entry in cast_entries
                if entry.get("name")
            ]
            cast_names = [name for name in cast_names if name][:10]

            director = None
            for crew_member in crew_entries:
                if crew_member.get("job") == "Director" and crew_member.get("name"):
                    director = str(crew_member["name"]).strip()
                    break

            credits_by_movie_id[movie_id] = {
                "director": director,
                "cast_names": cast_names,
            }

    return credits_by_movie_id


def get_or_create_genre(
    conn: sqlite3.Connection,
    genre_name: str,
    cache: dict[str, int],
) -> int:
    cached_id = cache.get(genre_name)
    if cached_id is not None:
        return cached_id

    conn.execute("INSERT OR IGNORE INTO genres(name) VALUES (?)", (genre_name,))
    row = conn.execute("SELECT id FROM genres WHERE name = ?", (genre_name,)).fetchone()
    if row is None:
        raise RuntimeError(f"Failed to fetch genre id for '{genre_name}'.")
    genre_id = int(row[0])
    cache[genre_name] = genre_id
    return genre_id


def ingest_movies(
    conn: sqlite3.Connection,
    movies_csv_path: Path,
    credits_by_movie_id: dict[int, dict[str, Any]],
) -> int:
    imported_count = 0
    genre_cache: dict[str, int] = {}

    with movies_csv_path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            raw_movie_id = row.get("id")
            if not raw_movie_id or not raw_movie_id.isdigit():
                continue

            movie_id = int(raw_movie_id)
            title = (row.get("title") or "").strip()
            if not title:
                continue

            release_date = (row.get("release_date") or "").strip() or None
            year = parse_year(release_date)
            overview = (row.get("overview") or "").strip() or None
            vote_average = row.get("vote_average")
            vote_count = row.get("vote_count")

            parsed_genres = parse_jsonish_list(row.get("genres"))
            genre_names = []
            seen_genres: set[str] = set()
            for genre in parsed_genres:
                name = str(genre.get("name", "")).strip()
                if not name or name in seen_genres:
                    continue
                seen_genres.add(name)
                genre_names.append(name)

            credits_data = credits_by_movie_id.get(movie_id, {})
            director = credits_data.get("director")
            cast_names = credits_data.get("cast_names", [])
            cast_json = json.dumps(cast_names, ensure_ascii=True)
            cast_text = ", ".join(cast_names) if cast_names else None

            conn.execute(
                """
                INSERT OR REPLACE INTO movies(
                    id, title, year, release_date, overview, director, cast_json, cast_names
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (movie_id, title, year, release_date, overview, director, cast_json, cast_text),
            )

            avg_rating = float(vote_average) if vote_average not in (None, "") else None
            votes = int(vote_count) if vote_count not in (None, "") else None
            conn.execute(
                """
                INSERT OR REPLACE INTO ratings(movie_id, avg_rating, vote_count)
                VALUES (?, ?, ?)
                """,
                (movie_id, avg_rating, votes),
            )

            for genre_name in genre_names:
                genre_id = get_or_create_genre(conn, genre_name, genre_cache)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO movie_genres(movie_id, genre_id)
                    VALUES (?, ?)
                    """,
                    (movie_id, genre_id),
                )

            imported_count += 1

    return imported_count


def validate_inputs(*paths: Path) -> None:
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing required file(s): " + ", ".join(missing))


def main() -> int:
    args = parse_args()
    log_path = setup_logging()
    LOGGER.info("Logging to file: %s", log_path)

    db_path = Path(args.db)
    schema_path = Path(args.schema)
    movies_csv_path = Path(args.movies_csv)
    credits_csv_path = Path(args.credits_csv)

    validate_inputs(schema_path, movies_csv_path, credits_csv_path)

    LOGGER.info("Loading credits from %s", credits_csv_path)
    credits_by_movie_id = load_credits(credits_csv_path)
    LOGGER.info("Loaded credits for %d movies", len(credits_by_movie_id))

    with sqlite3.connect(db_path) as conn:
        conn.execute(f"PRAGMA journal_mode = {args.journal_mode}")
        conn.execute("PRAGMA foreign_keys = ON")
        load_schema(conn, schema_path)
        if not args.keep_existing:
            LOGGER.info("Clearing existing data")
            reset_tables(conn)

        LOGGER.info("Importing movies from %s", movies_csv_path)
        imported_movies = ingest_movies(conn, movies_csv_path, credits_by_movie_id)
        conn.commit()

    LOGGER.info("Import complete: %d movies imported into %s", imported_movies, db_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
