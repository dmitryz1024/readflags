import os
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .mock_data import BOOKS, STATS
from .models import (
    EventInput, FeedbackInput, InputError, Mood, Recommendation,
    RecommendationInput, Stats, WaitlistInput,
)
from .moods import MOOD_LABELS


app = FastAPI(
    title="Read Flags",
    description="Д1 · Моки для интеграции фронтенда. Карточки и статистика фиксированы.",
    version="0.1.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
api = APIRouter(prefix="/api")
INVALID_INPUT = {422: {"model": InputError, "description": "Ошибка в данных запроса"}}


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    error = exc.errors()[0]
    field = error["loc"][-1]
    messages = {
        "session_id": "Передайте идентификатор сессии в формате UUID.",
        "request_id": "Укажите идентификатор подборки.",
        "mood_id": "Выберите одно из шести настроений.",
        "text": "Введите описание настроения длиной от 1 до 300 знаков.",
        "type": "Недопустимый тип события.",
        "verdict": "Выберите оценку «Попало» или «Не попало».",
        "consent": "Необходимо согласие на обработку почты.",
        "email": "Введите корректный адрес электронной почты.",
    }
    detail = messages.get(field, "Проверьте формат запроса.")
    if field == "body" and error["type"] == "value_error":
        detail = "Выберите одно настроение или введите непустое описание."
    return JSONResponse(status_code=422, content={"detail": detail})


@api.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@api.get("/moods")
def moods() -> list[Mood]:
    return [Mood(id=mood_id, label=label) for mood_id, label in MOOD_LABELS.items()]


@api.post("/events", status_code=204, responses=INVALID_INPUT)
def event(payload: EventInput) -> Response:
    return Response(status_code=204)


@api.post("/recommendations", responses=INVALID_INPUT)
def recommend(payload: RecommendationInput) -> Recommendation:
    return Recommendation(
        request_id=f"r_{uuid4().hex}",
        understood_as=MOOD_LABELS[payload.mood_id] if payload.mood_id else "Светлое чтение с юмором и дружеским теплом",
        fallback=payload.text is not None,
        books=BOOKS,
    )


@api.post("/feedback", status_code=204, responses=INVALID_INPUT)
def feedback(payload: FeedbackInput) -> Response:
    return Response(status_code=204)


@api.post("/waitlist", status_code=201, responses=INVALID_INPUT)
def waitlist(payload: WaitlistInput) -> dict:
    return {}


@api.get("/stats")
def stats() -> Stats:
    return STATS


app.include_router(api)
