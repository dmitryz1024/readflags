"""Проверки таблицы приёмки без сетевых вызовов и подтверждения настоящих книг."""

import asyncio
import csv
import json
from pathlib import Path

import pytest

from app.catalog import CatalogBook
from app.engine import InsufficientBooks
from app.moods import PRESETS
from scripts import eval as evaluation


def test_full_report_and_manual_fields_stay_empty(tmp_path, monkeypatch):
    raw = json.loads((Path(__file__).parents[1] / "data" / "books.json").read_text(encoding="utf-8"))[0]
    base = CatalogBook.model_validate(raw)
    books = [base.model_copy(update={"id": f"fixture{i}", "title": f"Тестовая книга {i}",
                                    "author": f"Тестовый автор {i}", "pages": 100, "verified": True,
                                    "profile": base.profile.model_copy(update={"warnings": [], "ending": "happy"})})
             for i in range(3)]
    calls = []

    async def resolve(text, client):
        calls.append(text)
        return PRESETS["comfort"], "Тестовый профиль", True

    monkeypatch.setattr(evaluation, "resolve_text", resolve)
    rows = asyncio.run(evaluation.evaluate(books))
    assert len(rows) == 30
    assert len(calls) == len(set(calls)) == 24
    assert [row["Тип"] for row in rows[:6]] == ["кнопка"] * 6
    assert all(row["Фолбэк"] == "да" for row in rows[6:])
    assert all(not row["Подходят книг (0–3)"] and not row["Комментарий Фёдора"] for row in rows)
    assert all(row[f"Книга {i}"] and row[f"Почему {i}"] for row in rows for i in range(1, 4))
    path = tmp_path / "eval.csv"
    evaluation.write_report(path, rows)
    with path.open(encoding="utf-8-sig", newline="") as report:
        saved = list(csv.DictReader(report, delimiter=";"))
    assert len(saved) == 30
    assert saved[-1]["Запрос"] == evaluation.TEXT_QUERIES[-1]


def test_unverified_catalog_cannot_produce_report_or_call_model(tmp_path, monkeypatch):
    async def unexpected_call(text):
        pytest.fail("Запрос к модели до проверки каталога")

    monkeypatch.setattr(evaluation, "resolve_text", unexpected_call)
    with pytest.raises(InsufficientBooks):
        asyncio.run(evaluation.evaluate([]))
    catalog = tmp_path / "books.json"
    catalog.write_text("[]", encoding="utf-8")
    output = tmp_path / "eval.csv"
    output.write_text("Ранее принятый отчёт", encoding="utf-8")
    assert evaluation.main(["--catalog", str(catalog), "--output", str(output)]) == 1
    assert output.read_text(encoding="utf-8") == "Ранее принятый отчёт"


def test_failed_publish_preserves_previous_report(tmp_path, monkeypatch):
    output = tmp_path / "eval.csv"
    output.write_text("Ранее принятый отчёт", encoding="utf-8")

    def failed_replace(source, destination):
        raise OSError("Файл открыт в редакторе")

    monkeypatch.setattr(evaluation.os, "replace", failed_replace)
    with pytest.raises(OSError):
        evaluation.write_report(output, [])
    assert output.read_text(encoding="utf-8") == "Ранее принятый отчёт"
    assert list(tmp_path.iterdir()) == [output]
