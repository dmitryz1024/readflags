import os
import random
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from starlette.concurrency import run_in_threadpool

from .database import Database, UnknownRecommendation
from .engine import InsufficientBooks, recommend_books
from .llm import API_DIR, resolve_text, text_client
from .models import (
    EventInput, FeedbackInput, InputError, Mood, Recommendation,
    RecommendationInput, Stats, WaitlistInput,
)
from .moods import MOOD_LABELS, PRESETS


@asynccontextmanager
async def lifespan(app: FastAPI):
    database = Database(Path(os.environ.get("READFLAGS_DB", API_DIR / "data" / "readflags.db")))
    database.initialize(Path(os.environ.get("READFLAGS_CATALOG", API_DIR / "data" / "books.json")))
    app.state.database = database
    async with text_client() as client:
        app.state.text_client = client
        yield


def allowed_origins(value: str) -> list[str]:
    """«http://a, http://b/» → два адреса: пробелы и слэш на конце ломали CORS."""
    return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]


app = FastAPI(
    title="Read Flags",
    description="Подбор книг по настроению и статистика чтения.",
    version="0.2.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(os.getenv("FRONTEND_ORIGIN", "http://localhost:3000,http://127.0.0.1:3000")),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
api = APIRouter(prefix="/api")
RNG = random.Random()
INVALID_INPUT = {422: {"model": InputError, "description": "Ошибка в данных запроса"}}


@app.exception_handler(UnknownRecommendation)
async def unknown_recommendation(request: Request, exc: UnknownRecommendation) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": "Подборка в этой сессии не найдена."})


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
def event(payload: EventInput, request: Request) -> Response:
    request.app.state.database.record_event(payload)
    return Response(status_code=204)


@api.post("/recommendations", responses={
    **INVALID_INPUT, 503: {"model": InputError, "description": "Недостаточно проверенных книг"},
})
async def recommend(payload: RecommendationInput, request: Request) -> Recommendation:
    database = request.app.state.database
    catalog = await run_in_threadpool(database.verified_books)
    if len(catalog) < 3:
        raise HTTPException(503, "Для подборки пока недостаточно проверенных книг.")
    if payload.mood_id is not None:
        target, label, fallback = PRESETS[payload.mood_id], MOOD_LABELS[payload.mood_id], False
    else:
        target, label, fallback = await resolve_text(payload.text, request.app.state.text_client)
    try:
        books = recommend_books(catalog, target, RNG)
    except InsufficientBooks:
        raise HTTPException(503, "Пока нет трёх проверенных книг под эти условия.") from None
    result = Recommendation(
        request_id=f"r_{uuid4().hex}", understood_as=label, fallback=fallback, books=books,
    )
    await run_in_threadpool(database.save_recommendation, payload, result)
    return result


@api.post("/feedback", status_code=204, responses=INVALID_INPUT)
def feedback(payload: FeedbackInput, request: Request) -> Response:
    request.app.state.database.rate(payload)
    return Response(status_code=204)


@api.post("/waitlist", status_code=201, responses=INVALID_INPUT)
def waitlist(payload: WaitlistInput, request: Request) -> dict:
    request.app.state.database.subscribe(payload)
    return {}


@api.get("/stats")
def stats(request: Request) -> Stats:
    return request.app.state.database.stats()


app.include_router(api)
