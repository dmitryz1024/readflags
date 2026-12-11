from urllib.parse import quote

from .models import BookLink


def search_links(title: str, author: str) -> list[BookLink]:
    query = quote(f"{title} {author}")
    return [
        BookLink(name="Литрес", url=f"https://www.litres.ru/search/?q={query}"),
        BookLink(name="НЭБ", url=f"https://rusneb.ru/search/?q={query}"),
    ]
