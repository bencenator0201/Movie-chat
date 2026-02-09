from app.query_parser import parse_query
#extend if needed with new genres

def test_recommend_intent_with_filters() -> None:
    parsed = parse_query("Recommend action movies from 2010 with rating above 7")
    assert parsed.intent == "recommend"
    assert "action" in parsed.genres
    assert parsed.year == 2010
    assert parsed.min_rating == 7.0


def test_movie_info_intent_with_title() -> None:
    parsed = parse_query('Tell me about "Inception"')
    assert parsed.intent == "movie_info"
    assert parsed.title == "Inception"


def test_unknown_intent() -> None:
    parsed = parse_query("hello there")
    assert parsed.intent == "unknown"

