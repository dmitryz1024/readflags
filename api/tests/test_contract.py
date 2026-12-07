import os
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)
SESSION = {"session_id": str(uuid4())}
MOODS = ["comfort", "unwind", "intrigue", "adventure", "think", "calm"]


def test_discovery():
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
def test_recommendation_contract(choice):
    response = client.post("/api/recommendations", json=SESSION | choice)
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"request_id", "understood_as", "fallback", "books"}
    assert data["request_id"] and data["understood_as"]
    assert data["fallback"] is (choice.get("text") is not None)
    books = data["books"]
    assert len(books) == len({b["id"] for b in books}) == len({b["author"] for b in books}) == 3
    for book in books:
        assert set(book) == {"id", "title", "author", "cover_url", "tags", "summary", "why", "where"}
        assert 2 <= len(book["tags"]) <= 3
        assert 300 <= len(book["summary"]) <= 500
        assert book["why"] and 2 <= len(book["where"]) <= 3
        for link in book["where"]:
            url = urlsplit(link["url"])
            assert link["name"] and url.scheme == "https" and url.netloc
            assert parse_qs(url.query)["q"] == [f"{book['title']} {book['author']}"]


def test_demo_flow():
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
        "visitors": 41, "recommendations": 57, "visitors_with_recommendation_pct": 78.0,
        "hit_rate_pct": 72.5, "subscribe_click_pct": 9.8, "waitlist": 3,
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
def test_invalid_input(path, fields):
    result = client.post(f"/api/{path}", json=SESSION | fields)
    assert result.status_code == 422
    detail = result.json()["detail"]
    assert isinstance(detail, str) and any("а" <= letter <= "я" for letter in detail.lower())


def test_frontend_preflight():
    origin = os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000")
    headers = {
        "Origin": origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    response = client.options("/api/recommendations", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
