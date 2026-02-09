from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import OpenAIResponder
from app.main import create_app


def _init_db(path: Path) -> None:
    schema_sql = Path("schema.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(path)
    conn.executescript(schema_sql)
    conn.execute(
        """
        INSERT INTO movies(id, title, year, release_date, overview, director, cast_json, cast_names)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            27205,
            "Inception",
            2010,
            "2010-07-16",
            "A thief steals corporate secrets through dream-sharing technology.",
            "Christopher Nolan",
            '["Leonardo DiCaprio", "Joseph Gordon-Levitt"]',
            "Leonardo DiCaprio, Joseph Gordon-Levitt",
        ),
    )
    conn.execute("INSERT INTO genres(name) VALUES (?)", ("Action",))
    genre_id = conn.execute("SELECT id FROM genres WHERE name = ?", ("Action",)).fetchone()[0]
    conn.execute(
        "INSERT INTO movie_genres(movie_id, genre_id) VALUES (?, ?)",
        (27205, genre_id),
    )
    conn.execute(
        "INSERT INTO ratings(movie_id, avg_rating, vote_count) VALUES (?, ?, ?)",
        (27205, 8.1, 12000),
    )
    conn.commit()
    conn.close()


def test_chat_movie_info(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "test.sqlite3"
    _init_db(db_path)

    def fake_generate(self, user_query, intent, movies):
        return f"Mocked answer for {intent} ({len(movies)} matches)"
    #not calling api, just assume the payload and intent is good"
    monkeypatch.setattr(OpenAIResponder, "generate_answer", fake_generate)

    app = create_app(
        Settings(
            db_path=str(db_path),
            model_id="gpt-4o-mini",
            max_results=5,
            max_new_tokens=32,
            temperature=0.0,
            openai_api_key="test-key",
            openai_base_url=None,
            openai_timeout=30.0,
        )
    )
    client = TestClient(app)

    response = client.post("/chat", json={"message": "Tell me about Inception"})
    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "movie_info"
    assert body["matches"][0]["title"] == "Inception"
    assert "Mocked answer" in body["answer"]
