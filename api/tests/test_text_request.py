import asyncio
import json
import time
from types import SimpleNamespace

import httpx
import pytest

from app import llm
from app.models import MoodId
from app.moods import PRESETS


@pytest.fixture(autouse=True)
def offline_settings(monkeypatch):
    monkeypatch.setattr(llm, "_text_settings", lambda: {})


def resolve(text):
    async def run():
        async with llm.text_client() as client:
            return await llm.resolve_text(text, client)
    return asyncio.run(run())


def test_separate_prohibitions_and_endings():
    target, _, _ = resolve("Хочу приключения без войны, но без открытого и без счастливого финала")
    assert "war" in target.excluded_warnings
    assert "happy" in target.excluded_endings
    assert "sad" not in target.excluded_endings
    target, _, _ = resolve("Хочу детектив без безнадёги")
    assert "sad" in target.excluded_endings


@pytest.mark.parametrize(("text", "mood"), [
    ("Грустно, хочу утешения", MoodId.comfort),
    ("Устал, хочу разгрузиться", MoodId.unwind),
    ("Скучно, хочу интриги", MoodId.intrigue),
    ("Хочу приключений", MoodId.adventure),
    ("Хочу подумать", MoodId.think),
    ("Тревожно, хочу спокойствия", MoodId.calm),
])
def test_missing_key_selects_nearest_preset(text, mood):
    target, understood, fallback = resolve(text)
    assert fallback is True
    assert understood
    assert target == PRESETS[mood]


def test_fallback_keeps_explicit_bans_and_page_limit():
    target, understood, fallback = resolve(
        "Приключения без войны, насилия, мата, абьюза и смерти близких. "
        "Без грустного финала. До 200 страниц."
    )
    assert fallback is True
    assert set(target.excluded_warnings) == set(llm.WARNING_WORDS)
    assert "sad" in target.excluded_endings
    assert target.max_pages == 200
    assert "до 200 страниц" in understood


def test_positive_warning_mention_does_not_add_ban():
    target, _, _ = resolve("Хочу приключения о войне, но без мата")
    assert target.excluded_warnings == ["profanity"]


def fake_sdk(monkeypatch, content):
    calls = []

    class Client:
        def __init__(self, **config):
            calls.append(config)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        async def achat(self, payload):
            calls.append(payload)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    monkeypatch.setattr(llm, "GigaChat", Client)
    monkeypatch.setattr(llm, "_text_settings", lambda: {"GIGACHAT_AUTH_KEY": "test-key"})
    return calls


def test_valid_sdk_response_and_independent_bans(monkeypatch):
    content = json.dumps({
        "target": {"pace": 4, "preferred_themes": ["приключения"], "max_pages": 300,
                   "excluded_warnings": ["war"]},
        "understood_as": "Динамичное приключение",
    })
    calls = fake_sdk(monkeypatch, f"```json\n{content}\n```")
    target, understood, fallback = resolve("Приключения без жестокости, до 200 страниц")
    assert fallback is False
    assert understood == "Динамичное приключение"
    assert target.pace == 4
    assert set(target.excluded_warnings) == {"war", "violence"}
    assert target.max_pages == 200
    assert calls[0]["credentials"] == "test-key"
    assert calls[0]["verify_ssl_certs"] is True
    assert calls[1]["messages"][1]["content"] == "Приключения без жестокости, до 200 страниц"


def test_profile_fields_next_to_target_are_moved_inside(monkeypatch):
    """Реальный ответ GigaChat на «без войны»: запрет лежит рядом с target, а не внутри."""
    content = json.dumps({
        "target": {"tension": 1, "pace": 2},
        "excluded_warnings": ["war"],
        "understood_as": "Тихая спокойная книга без войны",
    }, ensure_ascii=False)
    fake_sdk(monkeypatch, content)
    target, understood, fallback = resolve("Тревожно, хочу что-то тихое без войны")
    assert fallback is False
    assert understood == "Тихая спокойная книга без войны"
    assert target.tension == 1 and target.excluded_warnings == ["war"]


def test_unknown_top_level_field_still_falls_back(monkeypatch):
    fake_sdk(monkeypatch, '{"target":{"pace":4},"understood_as":"Быстро","mood":"x"}')
    assert resolve("Хочу приключений")[2] is True


@pytest.mark.parametrize("content", [
    "не JSON", "[]", '{"target":{"pace":9},"understood_as":"Быстро"}',
    '{"target":{"pace":true},"understood_as":"Быстро"}',
    '{"target":{"pace":4,"unknown":3},"understood_as":"Быстро"}',
    '{"target":{"pace":4,"excluded_warnings":["unknown"]},"understood_as":"Быстро"}',
])
def test_invalid_sdk_response_falls_back_with_bans(monkeypatch, content):
    fake_sdk(monkeypatch, content)
    target, _, fallback = resolve("Скучно, хочу интриги без жестокости")
    assert fallback is True
    assert target.tension == PRESETS[MoodId.intrigue].tension
    assert "violence" in target.excluded_warnings


def test_network_failure_falls_back(monkeypatch):
    async def unavailable(*args):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(llm, "_text_settings", lambda: {"GIGACHAT_CREDENTIALS": "test-key"})
    monkeypatch.setattr(llm, "_parse_text", unavailable)
    assert resolve("Хочу подумать")[2] is True


@pytest.mark.parametrize("error", [RuntimeError("sdk"), AttributeError("message"), KeyError("choices")])
def test_unexpected_sdk_error_falls_back(monkeypatch, error):
    async def broken(*args):
        raise error

    monkeypatch.setattr(llm, "_text_settings", lambda: {"GIGACHAT_CREDENTIALS": "test-key"})
    monkeypatch.setattr(llm, "_parse_text", broken)
    target, _, fallback = resolve("Скучно, хочу интриги без жестокости")
    assert fallback is True
    assert "violence" in target.excluded_warnings


def test_response_without_message_falls_back(monkeypatch):
    """Раньше AttributeError из ответа без message давал 500 вместо фолбэка."""
    fake_sdk(monkeypatch, None)

    class NoMessage:
        def __init__(self, **config):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        async def achat(self, payload):
            return SimpleNamespace(choices=[SimpleNamespace(message=None)])

    monkeypatch.setattr(llm, "GigaChat", NoMessage)
    assert resolve("Хочу подумать")[2] is True


def test_four_second_deadline_cancels_operation(monkeypatch):
    cancelled = []

    async def slow(*args):
        try:
            await asyncio.sleep(30)
        finally:
            cancelled.append(True)

    monkeypatch.setattr(llm, "_text_settings", lambda: {"GIGACHAT_CREDENTIALS": "test-key"})
    monkeypatch.setattr(llm, "_parse_text", slow)
    started = time.monotonic()
    target, _, fallback = resolve("Тревожно, без войны")
    elapsed = time.monotonic() - started
    assert 3.9 <= elapsed < 4.8
    assert cancelled == [True]
    assert fallback is True
    assert "war" in target.excluded_warnings


def test_caller_cancellation_propagates(monkeypatch):
    async def cancelled(*args):
        raise asyncio.CancelledError

    monkeypatch.setattr(llm, "_text_settings", lambda: {"GIGACHAT_CREDENTIALS": "test-key"})
    monkeypatch.setattr(llm, "_parse_text", cancelled)
    with pytest.raises(asyncio.CancelledError):
        resolve("Хочу подумать")
