from __future__ import annotations

"""Database retrieval helpers used by the chat API."""

from dataclasses import dataclass
from typing import Any, Sequence

from app.database import get_connection


BASE_MOVIE_SELECT = """
    SELECT
        m.id,
        m.title,
        m.year,
        m.overview,
        m.director,
        m.cast_names,
        r.avg_rating,
        r.vote_count,
        GROUP_CONCAT(DISTINCT g.name) AS genres
    FROM movies m
    LEFT JOIN ratings r ON r.movie_id = m.id
    LEFT JOIN movie_genres mg ON mg.movie_id = m.id
    LEFT JOIN genres g ON g.id = mg.genre_id
"""


@dataclass
class MovieRepository:
    db_path: str

    @staticmethod
    def _map_movie_row(row: dict[str, Any]) -> dict[str, Any]:
        raw_genres = row.get("genres") or ""
        genres = [item.strip() for item in raw_genres.split(",") if item.strip()]
        return {
            "id": row["id"],
            "title": row["title"],
            "year": row["year"],
            "overview": row["overview"],
            "director": row["director"],
            "cast_names": row["cast_names"],
            "avg_rating": row["avg_rating"],
            "vote_count": row["vote_count"],
            "genres": genres,
        }

    def _run_movie_query(
        self,
        where_sql: str,
        params: Sequence[Any],
        order_by_sql: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        query = f"""
            {BASE_MOVIE_SELECT}
            WHERE {where_sql}
            GROUP BY m.id
            ORDER BY {order_by_sql}
            LIMIT ?
        """
        query_params = [*params, limit]
        with get_connection(self.db_path) as conn:
            rows = conn.execute(query, query_params).fetchall()
        return [self._map_movie_row(dict(row)) for row in rows]

    def search_movies(self, title_query: str, limit: int = 5) -> list[dict[str, Any]]:
        like_query = f"%{title_query.strip()}%"
        return self._run_movie_query(
            where_sql="m.title LIKE ? COLLATE NOCASE",
            params=[like_query],
            order_by_sql="r.vote_count DESC, r.avg_rating DESC",
            limit=limit,
        )

    def get_movie_details(self, title: str) -> dict[str, Any] | None:
        matches = self._run_movie_query(
            where_sql="lower(m.title) = lower(?)",
            params=[title],
            order_by_sql="r.vote_count DESC, r.avg_rating DESC",
            limit=1,
        )
        if matches:
            return matches[0]

        fuzzy_matches = self.search_movies(title, limit=1)
        return fuzzy_matches[0] if fuzzy_matches else None

    def get_recommendations(
        self,
        genres: list[str] | None = None,
        year: int | None = None,
        min_rating: float | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        genre_filters = list(dict.fromkeys(g.lower() for g in (genres or [])))
        where_clauses: list[str] = []
        params: list[Any] = []

        if year is not None:
            where_clauses.append("m.year = ?")
            params.append(year)

        if min_rating is not None:
            where_clauses.append("r.avg_rating >= ?")
            params.append(min_rating)

        if genre_filters:
            placeholders = ",".join("?" for _ in genre_filters)
            where_clauses.append(
                f"""
                m.id IN (
                    SELECT mg2.movie_id
                    FROM movie_genres mg2
                    INNER JOIN genres g2 ON g2.id = mg2.genre_id
                    WHERE lower(g2.name) IN ({placeholders})
                    GROUP BY mg2.movie_id
                    HAVING COUNT(DISTINCT lower(g2.name)) = ?
                )
                """
            )
            params.extend(genre_filters)
            params.append(len(genre_filters))

        where_sql = " AND ".join(where_clauses) if where_clauses else "1 = 1"
        return self._run_movie_query(
            where_sql=where_sql,
            params=params,
            order_by_sql="r.avg_rating DESC, r.vote_count DESC",
            limit=limit,
        )
