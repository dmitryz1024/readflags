"""Целевой профиль чтения и шесть пресетов настроения."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .catalog import Rating, Theme, WarningTag
from .models import MoodId


Dimension = Literal["tone", "heaviness", "pace", "tension", "comfort", "depth", "complexity"]
Ending = Literal["happy", "bittersweet", "open", "sad"]
DIMENSIONS = ("tone", "heaviness", "pace", "tension", "comfort", "depth", "complexity")
Weight = Annotated[float, Field(gt=0, le=5, allow_inf_nan=False)]


class TargetProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tone: Rating | None = None
    heaviness: Rating | None = None
    pace: Rating | None = None
    tension: Rating | None = None
    comfort: Rating | None = None
    depth: Rating | None = None
    complexity: Rating | None = None
    weights: dict[Dimension, Weight] = Field(default_factory=dict)
    preferred_themes: list[Theme] = Field(default_factory=list)
    excluded_warnings: list[WarningTag] = Field(default_factory=list)
    excluded_endings: list[Ending] = Field(default_factory=list)
    max_pages: int | None = Field(default=None, strict=True, gt=0)

    @model_validator(mode="after")
    def require_preferences(self):
        if not any(getattr(self, field) is not None for field in DIMENSIONS) and not self.preferred_themes:
            raise ValueError("Укажите хотя бы одну характеристику чтения или тему.")
        if any(getattr(self, field) is None for field in self.weights):
            raise ValueError("Вес должен относиться к заданной характеристике.")
        for field in ("preferred_themes", "excluded_warnings", "excluded_endings"):
            values = getattr(self, field)
            if len(set(values)) != len(values):
                raise ValueError("Теги должны быть уникальны.")
        return self


MOOD_LABELS = {
    MoodId.comfort: "Грустно, хочу утешения",
    MoodId.unwind: "Устал, хочу разгрузиться",
    MoodId.intrigue: "Скучно, хочу интриги",
    MoodId.adventure: "Хочу приключений",
    MoodId.think: "Хочу подумать",
    MoodId.calm: "Тревожно, хочу спокойствия",
}


PRESETS: dict[MoodId, TargetProfile] = {
    MoodId.comfort: TargetProfile(
        tone=5, comfort=5, heaviness=1,
        weights={"tone": 2, "comfort": 2, "heaviness": 1.5},
        excluded_endings=["sad"],
    ),
    MoodId.unwind: TargetProfile(
        complexity=1, heaviness=1, pace=4,
        weights={"complexity": 2, "heaviness": 2, "pace": 1}, max_pages=350,
        preferred_themes=["юмор", "дружба"],
    ),
    MoodId.intrigue: TargetProfile(
        tension=5, pace=5, weights={"tension": 2, "pace": 1.5},
        preferred_themes=["тайна", "расследование"],
    ),
    MoodId.adventure: TargetProfile(
        pace=4, heaviness=2, weights={"pace": 2, "heaviness": 1},
        preferred_themes=["приключения", "путешествия"],
    ),
    MoodId.think: TargetProfile(
        depth=5, complexity=4, weights={"depth": 2, "complexity": 1},
        preferred_themes=["выбор", "общество", "поиск себя"],
    ),
    MoodId.calm: TargetProfile(
        tension=1, pace=2, comfort=4,
        weights={"tension": 2, "pace": 1.5, "comfort": 1},
        excluded_warnings=["violence"], preferred_themes=["природа", "дом"],
    ),
}
