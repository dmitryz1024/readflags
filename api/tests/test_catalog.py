import json
import re
from pathlib import Path


CATALOG = Path(__file__).resolve().parents[1] / "data" / "books.json"


def test_source_catalog():
    books = json.loads(CATALOG.read_text(encoding="utf-8"))
    assert isinstance(books, list)
    assert 100 <= len(books) <= 150

    ids = set()
    works = set()
    for book in books:
        for field in ("id", "title", "author", "source_annotation"):
            value = book.get(field)
            assert isinstance(value, str) and value.strip(), (book.get("id"), field)
        assert isinstance(book.get("verified"), bool), book["id"]
        assert book["id"] not in ids, book["id"]
        ids.add(book["id"])

        # У разных изданий одного произведения могут различаться кавычки, «ё» и пробелы.
        work = tuple(
            " ".join(re.findall(r"\w+", book[field].casefold().replace("ё", "е")))
            for field in ("author", "title")
        )
        assert work not in works, work
        works.add(work)
