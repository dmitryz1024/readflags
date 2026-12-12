"""Чистый подбор по проверенному каталогу, без сети и хранилища."""

import random

from .catalog import CatalogBook
from .links import search_links
from .models import BookCard
from .moods import DIMENSIONS, TargetProfile


THEME_BONUS = 2.0
THEME_WEIGHT = 0.5
DISTINCT_WEIGHT = 0.4
VARIETY_MARGIN = 4.0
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


def _evidence(book: CatalogBook, target: TargetProfile) -> list[tuple[str, float]]:
    """Причины в порядке силы: поля запроса, совпавшие темы, затем яркие черты самой книги."""
    contributions = field_contributions(book, target)
    evidence = [(_phrase(book, field), value) for field, value in contributions.items()]
    evidence.extend((f"тема «{theme}»", THEME_BONUS) for theme in book.profile.themes
                    if theme in target.preferred_themes)
    # Отличительные черты нужны, чтобы у трёх похожих книг «почему» не совпадало.
    evidence.extend((_phrase(book, field), DISTINCT_WEIGHT) for field in DIMENSIONS
                    if field not in contributions and getattr(book.profile, field) in (1, 5))
    evidence.extend((f"тема «{theme}»", THEME_WEIGHT) for theme in book.profile.themes
                    if theme not in target.preferred_themes)
    evidence.sort(key=lambda item: item[1], reverse=True)
    return evidence


def _why(reasons: list[str]) -> str:
    """Темы собираем в одну фразу: «тема «a», тема «b»» → «темы «a», «b»»."""
    themes = [r.removeprefix("тема ") for r in reasons if r.startswith("тема «")]
    parts = [r for r in reasons if not r.startswith("тема «")]
    if themes:
        parts.append(("темы " if len(themes) > 1 else "тема ") + ", ".join(themes))
    text = ", ".join(parts)
    return text[:1].upper() + text[1:] + "."


def _card(book: CatalogBook, target: TargetProfile, used: set[str]) -> BookCard:
    reasons: list[str] = []
    reused = 0
    for phrase, _ in _evidence(book, target):
        if phrase in reasons:
            continue
        if phrase in used:
            # Одну общую причину оставляем, остальные берём свои.
            if reused:
                continue
            reused += 1
        reasons.append(phrase)
        if len(reasons) == 3:
            break
    if len(reasons) < 2:
        # У запроса по одной теме может не быть точного совпадения.
        reasons.extend(_phrase(book, field) for field in ("tone", "pace")
                       if _phrase(book, field) not in reasons)
        reasons = reasons[:3]
    used.update(reasons)
    return BookCard(
        id=book.id, title=book.title, author=book.author,
        cover_url=str(book.cover_url) if book.cover_url else None,
        tags=reasons, summary=book.summary, why=_why(reasons),
        where=search_links(book.title, book.author), profile=book.profile,
    )


def recommend_books(books: list[CatalogBook], target: TargetProfile,
                    rng: random.Random | None = None) -> list[BookCard]:
    """Без rng результат детерминирован (тесты, eval). С rng книги, близкие к лучшей
    по счёту, перемешиваются, чтобы повторный запрос давал другую подборку."""
    candidates = [
        book for book in books
        if book.verified
        and not set(book.profile.warnings) & set(target.excluded_warnings)
        and book.profile.ending not in target.excluded_endings
        and (target.max_pages is None or book.pages <= target.max_pages)
    ]
    scores = {book.id: score_book(book, target) for book in candidates}
    ranked = sorted(candidates, key=lambda book: (-scores[book.id], book.id))[:10]
    if rng is not None and ranked:
        best = scores[ranked[0].id]
        pool = [book for book in ranked if scores[book.id] >= best - VARIETY_MARGIN]
        rng.shuffle(pool)
        ranked = pool + [book for book in ranked if book not in pool]
    picked = []
    authors = set()
    for book in ranked:
        author = " ".join(book.author.casefold().split())
        if author in authors or book in picked:
            continue
        picked.append(book)
        authors.add(author)
        if len(picked) == 3:
            break
    else:
        raise InsufficientBooks("Недостаточно проверенных книг разных авторов для этих условий.")
    # Показываем от самой подходящей; при равенстве сохраняем порядок выбора.
    picked.sort(key=lambda book: -scores[book.id])
    used: set[str] = set()
    return [_card(book, target, used) for book in picked]
