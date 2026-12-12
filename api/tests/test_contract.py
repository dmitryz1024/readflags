import os
import json
import sqlite3
from time import perf_counter
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import allowed_origins, app
from app import llm
from app.models import BookCard


SESSION = {"session_id": str(uuid4())}
MOODS = ["comfort", "unwind", "intrigue", "adventure", "think", "calm"]


@pytest.fixture
def api_paths(tmp_path, monkeypatch):
    """Тестовые карточки целиком синтетические и существуют только в tmp_path."""
    books = []
    for index in range(12):
        books.append({
            "id": f"fixture{index:03}", "title": f"История {index}",
            "author": f"Тестовый автор {index}", "year": 2026, "pages": 200,
            "edition_url": f"https://example.com/edition/{index}", "cover_url": None,
            "source_annotation": "Тестовая аннотация вымышленной книги.",
            "summary": "Это вымышленная история для проверки интерфейса и алгоритма. " * 6,
            "profile": {
                "tone": 5, "heaviness": 1, "pace": 3, "tension": 2,
                "comfort": 5, "depth": 4, "complexity": 3, "ending": "happy",
                "warnings": [], "themes": ["дружба", "путешествия"],
            },
            "verified": index != 11,
        })
    catalog = tmp_path / "books.json"
    catalog.write_text(json.dumps(books, ensure_ascii=False), encoding="utf-8")
    database = tmp_path / "readflags.db"
    monkeypatch.setenv("READFLAGS_CATALOG", str(catalog))
    monkeypatch.setenv("READFLAGS_DB", str(database))
    monkeypatch.setattr(llm, "_text_settings", lambda: {})
    return catalog, database


@pytest.fixture
def client(api_paths):
    with TestClient(app) as test_client:
        yield test_client


def test_discovery(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    moods = client.get("/api/moods").json()
    assert [mood["id"] for mood in moods] == MOODS
    assert all(set(mood) == {"id", "label"} and mood["label"] for mood in moods)
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) == {
        f"/api/{name}" for name in
        ("health", "moods", "events", "recommendations", "feedback", "waitlist", "stats")
    }


@pytest.mark.parametrize("choice", [
    *({"mood_id": mood} for mood in MOODS),
    {"text": "хочу что-то светлое, но без безнадёги", "mood_id": None},
    {"text": "я" * 300}, {"mood_id": "comfort", "text": None},
])
def test_recommendation_contract(client, choice):
    response = client.post("/api/recommendations", json=SESSION | choice)
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"request_id", "understood_as", "fallback", "books"}
    assert data["request_id"] and data["understood_as"]
    assert data["fallback"] is (choice.get("text") is not None)
    books = data["books"]
    assert len(books) == len({b["id"] for b in books}) == len({b["author"] for b in books}) == 3
    for book in books:
        assert set(book) == {"id", "title", "author", "cover_url", "tags", "summary", "why", "where", "profile"}
        profile = book["profile"]
        for scale in ("tone", "heaviness", "pace", "tension", "comfort", "depth", "complexity"):
            assert profile[scale] in range(1, 6)
        assert profile["ending"] in {"happy", "bittersweet", "open", "sad"}
        assert isinstance(profile["warnings"], list) and 2 <= len(profile["themes"]) <= 4
        assert 2 <= len(book["tags"]) <= 3
        assert 300 <= len(book["summary"]) <= 500
        assert book["why"] and 2 <= len(book["where"]) <= 3
        for link in book["where"]:
            url = urlsplit(link["url"])
            assert link["name"] and url.scheme == "https" and url.netloc
            assert parse_qs(url.query)["q"] == [f"{book['title']} {book['author']}"]


def test_profile_is_optional_and_matches_catalog(client, api_paths):
    """profile — обратно совместимое расширение: карточка без него валидна."""
    card = {"id": "x", "title": "Т", "author": "А", "cover_url": None, "tags": ["a", "b"],
            "summary": "я" * 300, "why": "Потому что.",
            "where": [{"name": "A", "url": "https://a"}, {"name": "B", "url": "https://b"}]}
    assert BookCard.model_validate(card).profile is None
    catalog = {book["id"]: book for book in json.loads(api_paths[0].read_text(encoding="utf-8"))}
    books = client.post("/api/recommendations", json=SESSION | {"mood_id": "calm"}).json()["books"]
    for book in books:
        assert book["profile"] == catalog[book["id"]]["profile"]


def test_demo_flow(client):
    def record(path, **fields):
        result = client.post(f"/api/{path}", json=SESSION | fields)
        assert result.status_code == 204
        assert result.content == b""

    record("events", type="page_view")
    choice = SESSION | {"mood_id": "comfort"}
    request_id = client.post("/api/recommendations", json=choice).json()["request_id"]
    assert client.post("/api/recommendations", json=choice).json()["request_id"] != request_id
    for action in ("where_click", "subscribe_click"):
        record("events", type=action, request_id=request_id)
    for verdict in ("hit", "miss"):
        record("feedback", request_id=request_id, verdict=verdict)
    result = client.post("/api/waitlist", json=SESSION | {"email": "name@example.com", "consent": True})
    assert result.status_code == 201
    assert result.json() == {}
    assert client.get("/api/stats").json() == {
        "visitors": 1, "recommendations": 2, "visitors_with_recommendation_pct": 100.0,
        "hit_rate_pct": 0.0, "subscribe_click_pct": 100.0, "waitlist": 1,
    }


@pytest.mark.parametrize(("path", "fields"), [
    ("recommendations", {}),
    ("recommendations", {"text": None, "mood_id": None}),
    ("recommendations", {"text": "хочу отдохнуть", "mood_id": "calm"}),
    ("recommendations", {"text": ""}), ("recommendations", {"text": " \t "}),
    ("recommendations", {"text": "я" * 301}), ("recommendations", {"mood_id": "unknown"}),
    ("recommendations", {"session_id": "bad", "mood_id": "comfort"}),
    ("events", {"type": "unknown"}),
    ("feedback", {"verdict": "hit"}), ("feedback", {"request_id": "r_1", "verdict": "unknown"}),
    ("waitlist", {"email": "bad", "consent": True}), ("waitlist", {"email": "name@example.com"}),
    ("waitlist", {"email": "name@example.com", "consent": False}),
    ("waitlist", {"email": "name@example.com", "consent": "true"}),
])
def test_invalid_input(client, path, fields):
    result = client.post(f"/api/{path}", json=SESSION | fields)
    assert result.status_code == 422
    detail = result.json()["detail"]
    assert isinstance(detail, str) and any("а" <= letter <= "я" for letter in detail.lower())


def test_frontend_preflight(client):
    origin = os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000").split(",")[0]
    headers = {
        "Origin": origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    response = client.options("/api/recommendations", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_empty_stats(client):
    assert client.get("/api/stats").json() == {
        "visitors": 0, "recommendations": 0, "visitors_with_recommendation_pct": 0.0,
        "hit_rate_pct": 0.0, "subscribe_click_pct": 0.0, "waitlist": 0,
    }


def test_stats_distinct_sessions_and_replaced_feedback(client):
    sessions = [{"session_id": str(uuid4())} for _ in range(4)]
    for session in sessions:
        for _ in range(2):
            assert client.post("/api/events", json=session | {"type": "page_view"}).status_code == 204
    requests = []
    for session in sessions[:2]:
        result = client.post("/api/recommendations", json=session | {"mood_id": "comfort"})
        requests.append(result.json()["request_id"])
    assert client.post("/api/recommendations", json=sessions[0] | {"mood_id": "think"}).status_code == 200
    for verdict in ("hit", "miss", "hit"):
        result = client.post("/api/feedback", json=sessions[0] | {
            "request_id": requests[0], "verdict": verdict,
        })
        assert result.status_code == 204
    assert client.post("/api/feedback", json=sessions[1] | {
        "request_id": requests[1], "verdict": "miss",
    }).status_code == 204
    for _ in range(2):
        assert client.post("/api/events", json=sessions[0] | {
            "type": "subscribe_click", "request_id": requests[0],
        }).status_code == 204
    for email in ("Reader@example.com", "reader@example.com"):
        assert client.post("/api/waitlist", json=sessions[0] | {
            "email": email, "consent": True,
        }).status_code == 201
    assert client.get("/api/stats").json() == {
        "visitors": 4, "recommendations": 3, "visitors_with_recommendation_pct": 50.0,
        "hit_rate_pct": 50.0, "subscribe_click_pct": 25.0, "waitlist": 1,
    }


def test_rates_never_exceed_100_without_page_view(client):
    """Подборка и клик из сессии без page_view (например, из /docs) не дают KR > 100 %."""
    viewer, outsider = ({"session_id": str(uuid4())} for _ in range(2))
    assert client.post("/api/events", json=viewer | {"type": "page_view"}).status_code == 204
    for session in (viewer, outsider):
        request_id = client.post("/api/recommendations", json=session | {"mood_id": "calm"}).json()["request_id"]
        assert client.post("/api/events", json=session | {
            "type": "subscribe_click", "request_id": request_id,
        }).status_code == 204
    stats = client.get("/api/stats").json()
    assert stats["visitors"] == 1 and stats["recommendations"] == 2
    assert stats["visitors_with_recommendation_pct"] == 100.0
    assert stats["subscribe_click_pct"] == 100.0


@pytest.mark.parametrize(("value", "expected"), [
    ("http://a:3000", ["http://a:3000"]),
    ("http://a:3000, http://b:3000/", ["http://a:3000", "http://b:3000"]),
    (" http://a:3000 ,,", ["http://a:3000"]),
])
def test_allowed_origins_tolerates_spaces_and_slashes(value, expected):
    assert allowed_origins(value) == expected


def test_unknown_or_other_session_cannot_rate_or_link_events(client):
    request_id = client.post("/api/recommendations", json=SESSION | {"mood_id": "comfort"}).json()["request_id"]
    assert client.post("/api/feedback", json=SESSION | {
        "request_id": request_id, "verdict": "hit",
    }).status_code == 204
    other_session = {"session_id": str(uuid4())}
    for session, identifier in ((SESSION, "missing"), (other_session, request_id)):
        assert client.post("/api/feedback", json=session | {
            "request_id": identifier, "verdict": "miss",
        }).status_code == 404
        assert client.post("/api/events", json=session | {
            "request_id": identifier, "type": "subscribe_click",
        }).status_code == 404
    stats = client.get("/api/stats").json()
    assert stats["hit_rate_pct"] == 100
    assert stats["subscribe_click_pct"] == 0


def test_invalid_waitlist_never_written(client):
    for fields in ({"email": "ok@example.com", "consent": False},
                   {"email": "bad", "consent": True},
                   {"email": "ok@example.com"}):
        assert client.post("/api/waitlist", json=SESSION | fields).status_code == 422
    assert client.get("/api/stats").json()["waitlist"] == 0


def test_preset_is_fast_and_never_uses_gigachat(client, monkeypatch):
    def unexpected_settings():
        raise AssertionError("Кнопка не должна обращаться к модели")

    monkeypatch.setattr(llm, "_text_settings", unexpected_settings)
    started = perf_counter()
    response = client.post("/api/recommendations", json=SESSION | {"mood_id": "comfort"})
    assert response.status_code == 200
    assert perf_counter() - started < 0.5


def test_restart_refreshes_catalog_and_preserves_history(api_paths):
    catalog_path, _ = api_paths
    with TestClient(app) as first:
        assert first.post("/api/events", json=SESSION | {"type": "page_view"}).status_code == 204
        result = first.post("/api/recommendations", json=SESSION | {"mood_id": "comfort"}).json()
        assert first.post("/api/feedback", json=SESSION | {
            "request_id": result["request_id"], "verdict": "hit",
        }).status_code == 204
        previous_stats = first.get("/api/stats").json()
    books = json.loads(catalog_path.read_text(encoding="utf-8"))
    removed_id = result["books"][0]["id"]
    books = [book for book in books if book["id"] != removed_id]
    books[0]["verified"] = False
    revoked_id = books[0]["id"]
    books[1]["title"] = "Обновлённая тестовая книга"
    catalog_path.write_text(json.dumps(books, ensure_ascii=False), encoding="utf-8")
    with TestClient(app) as second:
        assert second.get("/api/stats").json() == previous_stats
        eligible = {book.id: book for book in app.state.database.verified_books()}
        assert removed_id not in eligible and revoked_id not in eligible
        assert eligible[books[1]["id"]].title == "Обновлённая тестовая книга"
        cards = second.post("/api/recommendations", json=SESSION | {"mood_id": "comfort"}).json()["books"]
        assert all(book["id"] in eligible for book in cards)
        assert second.post("/api/feedback", json=SESSION | {
            "request_id": result["request_id"], "verdict": "miss",
        }).status_code == 204
        assert second.get("/api/stats").json()["hit_rate_pct"] == 0


def test_draft_only_catalog_returns_503_without_recording_recommendation(api_paths):
    catalog_path, _ = api_paths
    books = json.loads(catalog_path.read_text(encoding="utf-8"))
    for book in books:
        book["verified"] = False
    catalog_path.write_text(json.dumps(books, ensure_ascii=False), encoding="utf-8")
    with TestClient(app) as client:
        response = client.post("/api/recommendations", json=SESSION | {"mood_id": "comfort"})
        assert response.status_code == 503
        assert isinstance(response.json()["detail"], str)
        assert client.get("/api/stats").json()["recommendations"] == 0


def test_failed_catalog_refresh_rolls_back_whole_snapshot(client, api_paths):
    catalog_path, _ = api_paths
    before = [book.model_dump() for book in app.state.database.verified_books()]
    books = json.loads(catalog_path.read_text(encoding="utf-8"))
    books.append(books[0])
    catalog_path.write_text(json.dumps(books, ensure_ascii=False), encoding="utf-8")
    with pytest.raises((sqlite3.IntegrityError, ValueError)):
        app.state.database.initialize(catalog_path)
    assert [book.model_dump() for book in app.state.database.verified_books()] == before
