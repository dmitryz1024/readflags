"""Публичные модели контракта API."""

from enum import Enum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StrictBool, field_validator, model_validator

from .catalog import EmotionalProfile


class MoodId(str, Enum):
    comfort = "comfort"
    unwind = "unwind"
    intrigue = "intrigue"
    adventure = "adventure"
    think = "think"
    calm = "calm"


class Mood(BaseModel):
    id: MoodId
    label: str


class SessionInput(BaseModel):
    session_id: UUID


class RecommendationInput(SessionInput):
    mood_id: MoodId | None = None
    text: str | None = Field(default=None, min_length=1, max_length=300)

    @model_validator(mode="after")
    def check_choice(self):
        if (self.mood_id is None) == (self.text is None):
            raise ValueError("Нужно выбрать настроение или ввести текст.")
        if self.text is not None and not self.text.strip():
            raise ValueError("Описание настроения не может быть пустым.")
        return self


RequestId = Annotated[str, Field(min_length=1, pattern=r"\S")]


class EventInput(SessionInput):
    type: Literal["page_view", "where_click", "subscribe_click"]
    request_id: RequestId | None = None


class FeedbackInput(SessionInput):
    request_id: RequestId
    verdict: Literal["hit", "miss"]


class WaitlistInput(SessionInput):
    email: EmailStr
    consent: StrictBool

    @field_validator("consent")
    @classmethod
    def require_consent(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Требуется согласие на обработку почты.")
        return value


class BookLink(BaseModel):
    name: str
    url: str


class BookCard(BaseModel):
    id: str
    title: str
    author: str
    cover_url: str | None
    tags: list[str] = Field(min_length=2, max_length=3)
    summary: str = Field(min_length=300, max_length=500)
    why: str
    where: list[BookLink] = Field(min_length=2, max_length=3)
    # Необязательное расширение: сигналы книги для генеративной обложки и флажков.
    # Старые клиенты поле игнорируют, старые ответы без него остаются валидными.
    profile: EmotionalProfile | None = None


class Recommendation(BaseModel):
    request_id: str
    understood_as: str
    fallback: bool
    books: list[BookCard] = Field(min_length=3, max_length=3)


class Stats(BaseModel):
    visitors: int
    recommendations: int
    visitors_with_recommendation_pct: float
    hit_rate_pct: float
    subscribe_click_pct: float
    waitlist: int


class InputError(BaseModel):
    detail: str
