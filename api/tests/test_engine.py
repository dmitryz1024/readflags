"""Регрессии фильтров, формулы и разнообразия авторов."""

import json
import random
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import ValidationError

from app.catalog import CatalogBook
from app.engine import InsufficientBooks, recommend_books, score_book
from app.models import MoodId
from app.moods import PRESETS, TargetProfile


@pytest.fixture
def book_factory():
    raw = json.loads((Path(__file__).parents[1] / "data" / "books.json").read_text(encoding="utf-8"))[0]
    base = CatalogBook.model_validate(raw)

    def make(index, *, author=None, verified=True, pages=200, **profile):
        return base.model_copy(update={
            "id": f"test{index:03}", "author": author or f"Автор {index}",
            "verified": verified, "pages": pages,
            "profile": base.profile.model_copy(update={
                "tone": 3, "heaviness": 3, "pace": 3, "tension": 3,
                "comfort": 3, "depth": 3, "complexity": 3,
                "ending": "open", "warnings": [], "themes": ["дружба", "семья"],
                **profile,
            }),
        })

    return make


def test_score_only_supplied_fields_and_theme_bonus(book_factory):
    target = TargetProfile(tone=5, comfort=5, heaviness=1,
                           weights={"tone": 2, "comfort": 2, "heaviness": 1.5},
                           preferred_themes=["дружба", "тайна"])
    book = book_factory(1, tone=4, comfort=5, heaviness=2)
    assert score_book(book, target) == 2 * 3 + 2 * 4 + 1.5 * 3 + 2
    changed = book_factory(2, tone=4, comfort=5, heaviness=2, pace=5, tension=1, depth=5, complexity=1)
    assert score_book(changed, target) == score_book(book, target)


def test_filters_are_never_relaxed(book_factory):
    allowed = [book_factory(i) for i in range(1, 4)]
    rejected = [book_factory(4, verified=False), book_factory(5, warnings=["violence"]),
                book_factory(6, ending="sad"), book_factory(7, pages=351)]
    target = TargetProfile(tone=3, excluded_warnings=["violence"], excluded_endings=["sad"], max_pages=350)
    assert {book.id for book in recommend_books(rejected + allowed, target)} == {book.id for book in allowed}
    with pytest.raises(InsufficientBooks):
        recommend_books(rejected + allowed[:2], target)


def test_ranking_ties_and_author_diversity(book_factory):
    books = [book_factory(1, author="Один автор", tone=5),
             book_factory(2, author="  ОДИН   АВТОР ", tone=5),
             book_factory(3, tone=4), book_factory(4, tone=4), book_factory(5, tone=1)]
    target = TargetProfile(tone=5)
    assert [book.id for book in recommend_books(list(reversed(books)), target)] == ["test001", "test003", "test004"]


def test_diversity_uses_top_ten(book_factory):
    books = [book_factory(i, author="Один автор", tone=5) for i in range(10)]
    books += [book_factory(10, tone=1), book_factory(11, tone=1)]
    with pytest.raises(InsufficientBooks):
        recommend_books(books, TargetProfile(tone=5))


@pytest.mark.parametrize("mood", list(MoodId))
def test_presets_with_catalog_as_isolated_verified_fixture(mood):
    raw = json.loads((Path(__file__).parents[1] / "data" / "books.json").read_text(encoding="utf-8"))
    books = [CatalogBook.model_validate(row).model_copy(update={"verified": True}) for row in raw]
    target = PRESETS[mood]
    result = recommend_books(books, target)
    by_id = {book.id: book for book in books}
    assert len(result) == len({book.id for book in result}) == len({book.author for book in result}) == 3
    for card in result:
        book = by_id[card.id]
        assert not set(book.profile.warnings) & set(target.excluded_warnings)
        assert book.profile.ending not in target.excluded_endings
        assert target.max_pages is None or book.pages <= target.max_pages
        assert 2 <= len(card.tags) <= 3
        assert len(card.why.split(", ")) >= 2
        for link in card.where:
            assert parse_qs(urlsplit(link.url).query)["q"] == [f"{book.title} {book.author}"]


@pytest.mark.parametrize("values", [
    {}, {"tone": 6}, {"tone": True}, {"tone": 3, "weights": {"pace": 1}},
    {"tone": 3, "weights": {"tone": float("inf")}},
    {"tone": 3, "excluded_warnings": ["unknown"]},
])
def test_invalid_target_rejected(values):
    with pytest.raises(ValidationError):
        TargetProfile.model_validate(values)


@pytest.mark.parametrize("mood", list(MoodId))
def test_reasons_differ_between_cards(mood):
    raw = json.loads((Path(__file__).parents[1] / "data" / "books.json").read_text(encoding="utf-8"))
    books = [CatalogBook.model_validate(row) for row in raw]
    for seed in range(20):
        result = recommend_books(books, PRESETS[mood], random.Random(seed))
        assert len({card.why for card in result}) == 3


@pytest.mark.parametrize("mood", list(MoodId))
def test_random_variety_keeps_filters_and_quality(mood):
    raw = json.loads((Path(__file__).parents[1] / "data" / "books.json").read_text(encoding="utf-8"))
    books = [CatalogBook.model_validate(row) for row in raw]
    target = PRESETS[mood]
    by_id = {book.id: book for book in books}
    best = max(score_book(book, target) for book in books if book.id in
               {card.id for card in recommend_books(books, target)})
    selections = set()
    for seed in range(30):
        result = recommend_books(books, target, random.Random(seed))
        selections.add(frozenset(card.id for card in result))
        assert len({by_id[card.id].author for card in result}) == 3
        for card in result:
            book = by_id[card.id]
            assert not set(book.profile.warnings) & set(target.excluded_warnings)
            assert book.profile.ending not in target.excluded_endings
            assert target.max_pages is None or book.pages <= target.max_pages
            assert score_book(book, target) >= best - 4.0
    assert len(selections) > 1
