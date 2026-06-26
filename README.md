# Movie Conversational API (TMDB 5000 + OpenAI API)

 A simple FastAPI app that let's you talk with your movie data.

## Stack

- Python 3.11+
- FastAPI
- SQLite
- OpenAI API (`gpt-4o-mini` by default)

## Project Files

- `schema.sql`: database schema
- `load.py`: dataset ingestion script
- `app/main.py`: FastAPI application
- `app/query_parser.py`: intent and filter extraction
- `app/retriever.py`: SQL retrieval layer
- `app/llm.py`: OpenAI integration with fallback response

## 1) Install

```bash
pip install -r requirements.txt
```
(Use virtual env if possible)

## 2) Prepare Data

Place these files under `data/`:
- `tmdb_5000_movies.csv`
- `tmdb_5000_credits.csv`

Then ingest:

```bash
python load.py
```

Default output DB: `tmdb.sqlite3`

## 3) Configure OpenAI

Set environment variable:

```bash
OPENAI_API_KEY=key
```

You can also place it in `.env` (root) or `app/.env`:

```env
OPENAI_API_KEY=key
MODEL_ID=gpt-4o-mini
DB_PATH=tmdb.sqlite3
MAX_RESULTS=5
MAX_NEW_TOKENS=220
TEMPERATURE=0.2
```

## 4) Run API

```bash
uvicorn app.main:app --reload
```

## Environment Variables

- `OPENAI_API_KEY` (required for OpenAI calls)
- `MODEL_ID` (default: `gpt-4o-mini`)
- `DB_PATH` (default: `tmdb.sqlite3`)
- `MAX_RESULTS` (default: `5`)
- `MAX_NEW_TOKENS` (default: `220`)
- `TEMPERATURE` (default: `0.2`)
- `OPENAI_BASE_URL` (optional)
- `OPENAI_TIMEOUT` (default: `60` seconds)

## Endpoints

You can test it out on localhost:8000/docs interactivelly.

### `GET /health`

Health check and OpenAI config status.

### `GET /movies/search?query=Inception&limit=5`

Direct movie lookup endpoint for debugging.

### `POST /chat`

Main conversational endpoint.

Request:

```json
{
  "message": "Recommend action movies from 2010 with rating above 7",
  "limit": 5
}
```

Response example:

```json
{
  "intent": "recommend",
  "answer": "Here are some options ...",
  "matches": [
    {
      "id": 27205,
      "title": "Inception",
      "year": 2010,
      "genres": ["Action", "Science Fiction", "Adventure"],
      "avg_rating": 8.1,
      "director": "Christopher Nolan"
    }
  ],
  "model_id": "gpt-4o-mini",
  "llm_load_error": null
}
```

## Tests

```bash
pytest -q
```

## Approach Summary

1. Parse user text to detect intent (`recommend`, `movie_info`, `unknown`) and filters (`genre`, `year`, `rating`).
2. Retrieve relevant movies from SQLite using deterministic SQL.
3. Feed these records into OpenAI prompt for conversational answer generation.
4. If OpenAI call fails or key is missing, return deterministic fallback answer.

## Known Limitations

- Title matching is basic (`LIKE` + exact check), no advanced ranking.
- Recommendation is simple filter-based retrieval, no personalization.

## Possible upgrades:
- Semantic based RAG, ranking
- LLM intent summarizer

