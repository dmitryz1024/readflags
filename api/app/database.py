"""SQLite-хранилище каталога, подборок и событий демо."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from pydantic import TypeAdapter

from .catalog import CatalogBook
from .models import EventInput, FeedbackInput, Recommendation, RecommendationInput, Stats, WaitlistInput


def read_catalog(path: Path) -> list[CatalogBook]:
    return TypeAdapter(list[CatalogBook]).validate_json(path.read_bytes())


class UnknownRecommendation(Exception):
    """В этой сессии нет такой подборки."""


class Database:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=1)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db

    def initialize(self, catalog_path: Path) -> None:
        books = read_catalog(catalog_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS books (
                    id TEXT PRIMARY KEY, verified INTEGER NOT NULL, data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS recommendations (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
                    mood_id TEXT, understood_as TEXT NOT NULL,
                    fallback INTEGER NOT NULL, book_ids TEXT NOT NULL,
                    UNIQUE(id, session_id)
                );
                CREATE TABLE IF NOT EXISTS events (
                    session_id TEXT NOT NULL, type TEXT NOT NULL, request_id TEXT,
                    FOREIGN KEY (request_id, session_id) REFERENCES recommendations(id, session_id)
                );
                CREATE TABLE IF NOT EXISTS feedback (
                    request_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, verdict TEXT NOT NULL,
                    FOREIGN KEY (request_id, session_id) REFERENCES recommendations(id, session_id)
                );
                CREATE TABLE IF NOT EXISTS waitlist (
                    email TEXT PRIMARY KEY COLLATE NOCASE, session_id TEXT NOT NULL,
                    consent INTEGER NOT NULL CHECK(consent = 1)
                );
            """)
            # Заменяем только снимок каталога, одной транзакцией. История сохраняет id книг.
            db.execute("DELETE FROM books")
            db.executemany("INSERT INTO books VALUES (?, ?, ?)", (
                (book.id, book.verified, book.model_dump_json()) for book in books
            ))

    def verified_books(self) -> list[CatalogBook]:
        with self.connect() as db:
            return [CatalogBook.model_validate_json(data) for (data,) in
                    db.execute("SELECT data FROM books WHERE verified = 1 ORDER BY id")]

    def save_recommendation(self, payload: RecommendationInput, result: Recommendation) -> None:
        with self.connect() as db:
            db.execute("INSERT INTO recommendations VALUES (?, ?, ?, ?, ?, ?)", (
                result.request_id, str(payload.session_id), payload.mood_id, result.understood_as,
                result.fallback, json.dumps([book.id for book in result.books]),
            ))

    def record_event(self, payload: EventInput) -> None:
        with self.connect() as db:
            try:
                db.execute("INSERT INTO events VALUES (?, ?, ?)",
                           (str(payload.session_id), payload.type, payload.request_id))
            except sqlite3.IntegrityError as exc:
                raise UnknownRecommendation from exc

    def rate(self, payload: FeedbackInput) -> None:
        with self.connect() as db:
            # Проверка пары до UPSERT исключает замену оценки чужой сессией.
            cursor = db.execute("""
                INSERT INTO feedback (request_id, session_id, verdict)
                SELECT id, session_id, ? FROM recommendations WHERE id = ? AND session_id = ?
                ON CONFLICT(request_id) DO UPDATE SET verdict = excluded.verdict
            """, (payload.verdict, payload.request_id, str(payload.session_id)))
            if not cursor.rowcount:
                raise UnknownRecommendation

    def subscribe(self, payload: WaitlistInput) -> None:
        with self.connect() as db:
            db.execute("INSERT INTO waitlist VALUES (?, ?, ?) ON CONFLICT(email) DO NOTHING",
                       (payload.email, str(payload.session_id), payload.consent))

    def stats(self) -> Stats:
        with self.connect() as db:
            # Доли считаем только по сессиям с page_view: иначе запрос мимо главной
            # (например, из /docs) поднимает KR выше 100 %.
            visitors, total, readers, voters, hits, clicks, emails = db.execute("""
                WITH visitors AS (SELECT DISTINCT session_id FROM events WHERE type='page_view')
                SELECT
                    (SELECT count(*) FROM visitors),
                    (SELECT count(*) FROM recommendations),
                    (SELECT count(DISTINCT session_id) FROM recommendations
                     WHERE session_id IN visitors),
                    (SELECT count(*) FROM feedback),
                    (SELECT count(*) FROM feedback WHERE verdict='hit'),
                    (SELECT count(DISTINCT session_id) FROM events
                     WHERE type='subscribe_click' AND session_id IN visitors),
                    (SELECT count(*) FROM waitlist)
            """).fetchone()

        def percent(count: int, base: int) -> float:
            return count * 100 / base if base else 0.0

        return Stats(visitors=visitors, recommendations=total, waitlist=emails,
                     visitors_with_recommendation_pct=percent(readers, visitors),
                     hit_rate_pct=percent(hits, voters), subscribe_click_pct=percent(clicks, visitors))
