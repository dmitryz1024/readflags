"""Подготовить черновики или открыть их для поштучной проверки человеком."""

import argparse
import json
import os
import random
import sys
import tempfile
from pathlib import Path

import httpx
from filelock import FileLock, Timeout
from gigachat.exceptions import GigaChatException
from pydantic import ValidationError

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.catalog import CatalogBook, Draft
from app.llm import API_DIR, catalog_client, generate_draft
from app.moods import MOOD_LABELS


def candidate_moods(book: dict) -> dict[str, bool]:
    """Редакторские критерии покрытия Д3, применяемые до ранжирования."""
    p = book["profile"]
    return {
        "comfort": p["tone"] >= 4 and p["comfort"] >= 4 and p["heaviness"] <= 2 and p["ending"] != "sad",
        "unwind": p["complexity"] <= 3 and p["heaviness"] <= 2 and p["pace"] >= 3
                  and book.get("pages", 10000) <= 350,
        "intrigue": p["tension"] >= 4 and p["pace"] >= 4,
        "adventure": p["pace"] >= 3 and p["heaviness"] <= 4
                     and bool(set(p["themes"]) & {"приключения", "путешествия"}),
        "think": p["depth"] >= 4 and p["complexity"] >= 3,
        "calm": p["pace"] <= 3 and p["tension"] <= 2 and "violence" not in p["warnings"],
    }


def existing_draft(book: dict) -> Draft | None:
    fields = {k: book[k] for k in ("summary", "profile") if k in book}
    if fields or book["verified"]:
        return Draft.model_validate(fields)
    return None


def load_catalog(path: Path) -> list[dict]:
    books = json.loads(path.read_text(encoding="utf-8"))
    ids = set()
    for book in books:
        for field in ("id", "title", "author", "source_annotation"):
            if not isinstance(book.get(field), str) or not book[field].strip():
                raise ValueError(f"В каталоге отсутствует {field}")
        if book["id"] in ids or not isinstance(book.get("verified"), bool):
            raise ValueError(f"Проверьте id и verified у {book['id']}")
        ids.add(book["id"])
        if book["verified"]:
            CatalogBook.model_validate(book)
        else:
            existing_draft(book)
    return books


def save_book(path: Path, original: dict, changes: dict) -> None:
    with FileLock(str(path) + ".lock", timeout=10):
        books = load_catalog(path)
        current = next((b for b in books if b["id"] == original["id"]), None)
        if current != original:
            raise ValueError(f"Карточка {original['id']} изменилась во время работы. Повторите запуск.")
        current.update(changes)
        if current["verified"]:
            CatalogBook.model_validate(current)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8",
                                         newline="\n", delete=False) as out:
            tmp = Path(out.name)
            try:
                json.dump(books, out, ensure_ascii=False, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            except BaseException:
                out.close()
                tmp.unlink(missing_ok=True)
                raise
        try:
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def generate(path: Path, pending: list[dict]) -> int:
    if not pending:
        return 0
    failures = 0
    with catalog_client() as client:
        for index, book in enumerate(pending, start=1):
            try:
                draft = generate_draft(client, book)
            except ValidationError as error:
                failures += 1
                issues = ", ".join(".".join(map(str, e["loc"])) or e["type"] for e in error.errors())
                print(f"{book['id']}: три невалидных ответа ({issues}), оставлена для повтора.", flush=True)
                continue
            save_book(path, book, draft.model_dump())
            print(f"{index}/{len(pending)} {book['id']} — черновик сохранён.", flush=True)
    return int(bool(failures))


def review(path: Path, pending: list[dict]) -> None:
    for book in pending:
        print(f"\n{book['id']} · {book['title']} · {book['author']}\n"
              f"Аннотация: {book['source_annotation']}\nСаммари: {book['summary']}\n"
              f"Профиль: {json.dumps(book['profile'], ensure_ascii=False)}")
        answer = input("Факты, отсутствие спойлеров, финал, предупреждения и оценки проверены? "
                       "[да / Enter — пропустить / выход] ").strip().lower()
        if answer == "выход":
            break
        if answer == "да":
            save_book(path, book, {"verified": True})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review", action="store_true", help="проверить черновики вручную")
    mode.add_argument("--status", action="store_true", help="проверить схему и вывести счётчики")
    mode.add_argument("--check", action="store_true", help="проверить полный каталог и численные критерии Д3")
    mode.add_argument("--audit", action="store_true", help="показать выборку из 20 карточек для приёмки")
    parser.add_argument("--catalog", type=Path, default=API_DIR / "data" / "books.json")
    parser.add_argument("--limit", type=int, help="обработать не более N карточек")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit должен быть положительным")
    try:
        books = load_catalog(args.catalog)
        ready = [book for book in books if "profile" in book]
        verified = sum(book["verified"] for book in ready)
        print(f"Книг: {len(books)}, с профилем: {len(ready)}, проверено человеком: {verified}.", flush=True)
        if args.check or args.status:
            counts = []
            for mood in MOOD_LABELS:
                candidates = [b for b in ready if candidate_moods(b)[mood]]
                confirmed = sum(b["verified"] for b in candidates)
                counts.append(confirmed)
                print(f"{mood.value}: кандидатов {len(candidates)}, проверено человеком "
                      f"{confirmed}")
            if args.check:
                for book in books:
                    CatalogBook.model_validate(book)
                return int(not (100 <= len(books) <= 150 and verified >= 100 and min(counts) >= 10))
            return 0
        if args.audit:
            for book in random.Random(42).sample(ready, min(20, len(ready))):
                print(f"\n{book['id']} · {book['title']}\nИсходник: {book['source_annotation']}"
                      f"\nСаммари: {book['summary']}\nПрофиль: "
                      f"{json.dumps(book['profile'], ensure_ascii=False)}")
            return 0
        if args.review:
            review(args.catalog, [b for b in ready if not b["verified"]][:args.limit])
            return 0
        return generate(args.catalog, [b for b in books if "profile" not in b][:args.limit])
    except (httpx.HTTPError, GigaChatException) as error:
        status = next((x for x in error.args if type(x) is int), None)
        print(f"Ошибка GigaChat: {type(error).__name__}. HTTP {status or '—'}. "
              "После устранения причины повторите команду.", file=sys.stderr)
    except (ValueError, OSError, Timeout) as error:
        print(str(error), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
