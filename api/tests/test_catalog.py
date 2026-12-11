import json
import re
from pathlib import Path

from app.catalog import CatalogBook

CATALOG = Path(__file__).resolve().parents[1] / "data" / "books.json"


def test_source_catalog():
    books = json.loads(CATALOG.read_text(encoding="utf-8"))
    assert isinstance(books, list)
    assert 100 <= len(books) <= 150

    ids = set()
    works = set()
    for book in books:
        CatalogBook.model_validate(book)
        assert all(book[field].strip() for field in ("id", "title", "author", "source_annotation"))
        assert book["id"] not in ids, book["id"]
        ids.add(book["id"])

        # У разных изданий одного произведения могут различаться кавычки, «ё» и пробелы.
        work = tuple(
            " ".join(re.findall(r"\w+", book[field].casefold().replace("ё", "е")))
            for field in ("author", "title")
        )
        assert work not in works, work
        works.add(work)
