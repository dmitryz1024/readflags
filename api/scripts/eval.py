"""Прогон 30 запросов для ручной приёмки качества подборок Фёдором."""

import argparse
import asyncio
import csv
import os
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import read_catalog
from app.engine import InsufficientBooks, recommend_books
from app.llm import API_DIR, resolve_text, text_client
from app.moods import MOOD_LABELS, PRESETS


TEXT_QUERIES = (
    "Грустно, хочется тёплой истории и надежды.",
    "Хочу что-то светлое, но без безнадёги.",
    "Нужна добрая книга о дружбе, без грустного финала.",
    "Хочется уюта, дома и поддержки.",
    "Устал после работы, хочу разгрузиться.",
    "Нужна смешная лёгкая книга до 350 страниц.",
    "Хочу отдохнуть с простым текстом и быстрым сюжетом.",
    "Посоветуйте что-нибудь лёгкое с юмором, без войны.",
    "Скучно, хочу интриги и неожиданных поворотов.",
    "Нужен детектив с расследованием и быстрым темпом.",
    "Хочу напряжённую загадку, без жестокости.",
    "Хочу тайну, от которой трудно оторваться.",
    "Хочу приключений и путешествий.",
    "Нужна динамичная история об экспедиции.",
    "Хочу отправиться в путешествие вместе с героями, без войны.",
    "Приключения с юмором и дружбой, без грустного финала.",
    "Хочу подумать о смысле жизни.",
    "Нужна сложная книга о выборе и обществе.",
    "Хочется философских размышлений и поиска себя.",
    "Хочу глубокую историю о памяти, без нецензурной брани.",
    "Тревожно, хочу спокойствия.",
    "Нужна тихая книга о природе, без жестокости.",
    "Хочу неторопливую историю без войны и абьюза.",
    "Нервничаю, хочется спокойного чтения без смерти близких.",
)
FIELDS = (
    "№", "Тип", "Запрос", "Поняли так", "Фолбэк",
    "Книга 1", "Почему 1", "Книга 2", "Почему 2", "Книга 3", "Почему 3",
    "Подходят книг (0–3)", "Комментарий Фёдора",
)


async def evaluate(books, client=None) -> list[dict]:
    """Использует тот же разбор и движок, что и HTTP API, без записи статистики."""
    verified = [book for book in books if book.verified]
    if len(verified) < 3:
        raise InsufficientBooks("Для оценки нужны хотя бы три проверенные книги разных авторов.")
    rows = []
    queries = [(mood, MOOD_LABELS[mood]) for mood in MOOD_LABELS]
    queries.extend((None, text) for text in TEXT_QUERIES)
    for number, (mood, query) in enumerate(queries, start=1):
        if mood is None:
            target, label, fallback = await resolve_text(query, client)
        else:
            target, label, fallback = PRESETS[mood], MOOD_LABELS[mood], False
        try:
            result = recommend_books(verified, target)
        except InsufficientBooks as exc:
            raise InsufficientBooks(f"Запрос {number} «{query}»: {exc}") from exc
        row = dict.fromkeys(FIELDS, "")
        row.update({"№": number, "Тип": "текст" if mood is None else "кнопка",
                    "Запрос": query, "Поняли так": label, "Фолбэк": "да" if fallback else "нет"})
        for index, book in enumerate(result, start=1):
            row[f"Книга {index}"] = f"{book.title} — {book.author} [{book.id}]"
            row[f"Почему {index}"] = book.why
        rows.append(row)
    return rows


def write_report(path: Path, rows: list[dict]) -> None:
    """Публикует готовую таблицу атомарно, сохраняя прежний отчёт при сбое."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="",
                                     dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            writer = csv.DictWriter(output, fieldnames=FIELDS, delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
            output.flush()
            os.fsync(output.fileno())
        except BaseException:
            output.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=API_DIR / "data" / "books.json")
    parser.add_argument("--output", type=Path, default=API_DIR / "data" / "eval-run.csv")
    args = parser.parse_args(argv)
    try:
        books = read_catalog(args.catalog)
        async def run():
            async with text_client() as client:
                return await evaluate(books, client)

        rows = asyncio.run(run())
        write_report(args.output, rows)
    except (ValueError, OSError) as exc:
        print(f"Прогон не завершён: {exc}", file=sys.stderr)
        return 1
    print(f"Сохранены 30 запросов: {args.output}. Фолбэков: "
          f"{sum(row['Фолбэк'] == 'да' for row in rows)}.")
    print("Фёдор заполняет число подходящих книг. Критерий приёмки — "
          "не менее 21 строки с двумя или тремя подходящими книгами.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
