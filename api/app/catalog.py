"""Контракт генерируемой части карточки. Выбор из фиксированных словарей."""

from typing import Annotated, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator


Theme = Literal[
    "дружба", "семья", "любовь", "детство", "взросление", "дом",
    "природа", "животные", "путешествия", "приключения", "поиск себя",
    "творчество", "память", "общество", "свобода", "власть", "выбор",
    "тайна", "расследование", "наука", "магия", "одиночество", "утрата",
    "надежда", "юмор", "выживание",
]
Rating = Annotated[int, Field(strict=True, ge=1, le=5)]
WarningTag = Literal["violence", "profanity", "death_of_loved_one", "abuse", "war"]


class EmotionalProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tone: Rating
    heaviness: Rating
    pace: Rating
    tension: Rating
    comfort: Rating
    depth: Rating
    complexity: Rating
    ending: Literal["happy", "bittersweet", "open", "sad"]
    warnings: list[WarningTag]
    themes: list[Theme] = Field(min_length=2, max_length=4)

    @field_validator("themes", "warnings")
    @classmethod
    def unique_tags(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("Теги должны быть уникальны")
        return values


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=300, max_length=500)]
    profile: EmotionalProfile

    @field_validator("summary")
    @classmethod
    def russian_text(cls, value: str) -> str:
        if not any("а" <= c <= "я" or c == "ё" for c in value.lower()):
            raise ValueError("Саммари должно быть на русском")
        return value


class CatalogBook(Draft):
    """Полная карточка для редакторской приёмки."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    author: str = Field(min_length=1)
    year: int = Field(strict=True, gt=0)
    pages: int = Field(strict=True, gt=0)
    edition_url: AnyHttpUrl
    cover_url: AnyHttpUrl | None
    source_annotation: str = Field(min_length=1)
    verified: StrictBool
