"""Чистый подбор по проверенному каталогу, без сети и хранилища."""

from .catalog import CatalogBook
from .links import search_links
from .models import BookCard
from .moods import DIMENSIONS, TargetProfile


THEME_BONUS = 2.0
FEATURE_PHRASES = {
    "tone": ("мрачный тон", "сдержанный тон", "светлый тон"),
    "heaviness": ("эмоционально лёгкое чтение", "умеренная эмоциональная нагрузка", "эмоционально насыщенное чтение"),
    "pace": ("неторопливое повествование", "размеренный темп", "быстрое развитие событий"),
    "tension": ("спокойная атмосфера", "умеренное напряжение", "напряжённая интрига"),
    "comfort": ("сдержанная атмосфера", "мягкая поддержка", "ощущение тепла и поддержки"),
    "depth": ("развлекательная история", "повод для размышлений", "глубокие темы для размышлений"),
    "complexity": ("простой язык", "чтение, требующее внимания", "сложный текст для вдумчивого чтения"),
}


class InsufficientBooks(ValueError):
    """После фильтров в первой десятке нет трёх разных авторов."""


def field_contributions(book: CatalogBook, target: TargetProfile) -> dict[str, float]:
    return {
        field: target.weights.get(field, 1.0) * (4 - abs(getattr(book.profile, field) - getattr(target, field)))
        for field in DIMENSIONS if getattr(target, field) is not None
    }


def score_book(book: CatalogBook, target: TargetProfile) -> float:
    matching_themes = set(book.profile.themes) & set(target.preferred_themes)
    return sum(field_contributions(book, target).values()) + THEME_BONUS * len(matching_themes)


def _phrase(book: CatalogBook, field: str) -> str:
    value = getattr(book.profile, field)
    index = 0 if value <= 2 else 2 if value >= 4 else 1
    return FEATURE_PHRASES[field][index]


def _card(book: CatalogBook, target: TargetProfile) -> BookCard:
    contributions = field_contributions(book, target)
    evidence = [(_phrase(book, field), value) for field, value in contributions.items()]
    evidence.extend((f"тема «{theme}»", THEME_BONUS) for theme in book.profile.themes
                    if theme in target.preferred_themes)
    evidence.sort(key=lambda item: item[1], reverse=True)
    reasons = [phrase for phrase, _ in evidence[:3]]
    if len(reasons) < 2:
        # У запроса по одной теме может не быть точного совпадения.
        reasons.extend(_phrase(book, field) for field in ("tone", "pace")
                       if _phrase(book, field) not in reasons)
    tags = reasons[:3]
    return BookCard(
        id=book.id, title=book.title, author=book.author,
        cover_url=str(book.cover_url) if book.cover_url else None,
        tags=tags, summary=book.summary, why=(", ".join(reasons)).capitalize() + ".",
        where=search_links(book.title, book.author),
    )


def recommend_books(books: list[CatalogBook], target: TargetProfile) -> list[BookCard]:
    candidates = [
        book for book in books
        if book.verified
        and not set(book.profile.warnings) & set(target.excluded_warnings)
        and book.profile.ending not in target.excluded_endings
        and (target.max_pages is None or book.pages <= target.max_pages)
    ]
    ranked = sorted(candidates, key=lambda book: (-score_book(book, target), book.id))[:10]
    chosen = []
    authors = set()
    ids = set()
    for book in ranked:
        author = " ".join(book.author.casefold().split())
        if author in authors or book.id in ids:
            continue
        chosen.append(_card(book, target))
        authors.add(author)
        ids.add(book.id)
        if len(chosen) == 3:
            return chosen
    raise InsufficientBooks("Недостаточно проверенных книг разных авторов для этих условий.")
