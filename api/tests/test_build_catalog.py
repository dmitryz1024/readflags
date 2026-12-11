import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.catalog import Draft
from app.llm import generate_draft
from scripts import build_catalog as build


def draft_data():
    return {
        "summary": ("В этой истории друзья вместе отправляются в дальний путь. " * 6).strip(),
        "profile": {
            "tone": 4, "heaviness": 2, "pace": 3, "tension": 2, "comfort": 4,
            "depth": 3, "complexity": 2, "ending": "happy", "warnings": [],
            "themes": ["дружба", "путешествия"],
        },
    }


def source(book_id):
    return {"id": book_id, "title": "Книга", "author": "Автор",
            "source_annotation": "Друзья отправляются в путь.", "verified": False,
            "year": 2015, "pages": 224, "cover_url": None, "edition_url": "https://example.com/book"}


@pytest.mark.parametrize(("field", "value"), [
    ("tone", 0), ("pace", 6), ("depth", True), ("ending", "unknown"),
    ("warnings", ["новое"]), ("themes", ["магия", "магия"]), ("themes", ["дом"]),
])
def test_invalid_profile(field, value):
    data = draft_data()
    data["profile"][field] = value
    with pytest.raises(ValidationError):
        Draft.model_validate(data)


def test_model_response_repaired():
    valid = json.dumps(draft_data(), ensure_ascii=False)
    answers = iter(["не JSON", valid.replace(draft_data()["summary"], "Мало."), f"```json\n{valid}\n```"])
    def chat(_):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=next(answers)))])

    draft = generate_draft(SimpleNamespace(chat=chat), source("b001"))
    assert draft.model_dump() == draft_data()


def test_repair_keeps_valid_summary_when_only_profile_needed():
    first = draft_data()
    first["profile"]["warnings"] = ["неизвестно"]
    second = draft_data()
    second["summary"] = "Коротко."
    answers = iter([first, second])

    def chat(_):
        message = SimpleNamespace(content=json.dumps(next(answers)))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    draft = generate_draft(SimpleNamespace(chat=chat), source("b001"))
    assert draft.model_dump() == draft_data()


def test_model_tag_numbers_are_decoded_against_their_own_lists():
    data = draft_data()
    data["profile"].update(themes=[1, 9], warnings=[5])
    message = SimpleNamespace(content=json.dumps(data))
    client = SimpleNamespace(chat=lambda _: SimpleNamespace(choices=[SimpleNamespace(message=message)]))
    draft = generate_draft(client, source("b001"))
    assert draft.profile.themes == ["дружба", "путешествия"]
    assert draft.profile.warnings == ["war"]
    data["profile"]["themes"] = [True, 0, 27]
    message.content = json.dumps(data)
    with pytest.raises(ValidationError):
        generate_draft(client, source("b001"))


def test_resume_and_review(tmp_path, monkeypatch):
    path = tmp_path / "books.json"
    original = [source("b001"), source("b002")]
    path.write_text(json.dumps(original), encoding="utf-8")
    monkeypatch.setattr(build, "catalog_client", lambda: nullcontext(None))

    def simulate_disconnect(_, book):
        if book["id"] == "b002":
            raise ConnectionError
        return Draft.model_validate(draft_data())

    monkeypatch.setattr(build, "generate_draft", simulate_disconnect)
    with pytest.raises(ConnectionError):
        build.generate(path, original)
    first, second = build.load_catalog(path)
    assert first["profile"] and not first["verified"] and second == original[1]

    monkeypatch.setattr(build, "generate_draft", lambda _, b: Draft.model_validate(draft_data()))
    monkeypatch.setattr("sys.argv", ["build_catalog", "--catalog", str(path)])
    assert build.main() == 0
    books = build.load_catalog(path)
    assert books[0] == first
    assert not any(b["verified"] for b in books)
    replies = iter(["", "да"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    build.review(path, books)
    assert [b["verified"] for b in build.load_catalog(path)] == [False, True]
    with pytest.raises(ValueError, match="изменилась"):
        build.save_book(path, books[1], {"verified": False})
