# Read Flags

1. При первом запуске скопируй `.env.example` в `.env`. Впиши ключ в `GIGACHAT_CREDENTIALS` и контакт команды в `NEXT_PUBLIC_PRIVACY_EMAIL`. Без ключа текст разбирается по ключевым словам.
2. Запусти `docker compose up --build` и открой [сайт](http://127.0.0.1:3000) или [статистику](http://127.0.0.1:3000/stats). API доступен [на порту 8000](http://127.0.0.1:8000/docs). Статистика хранится в томе SQLite.
3. В каталоге уже подтверждены 108 книг. Для проверки новых карточек используй `python api/scripts/build_catalog.py --review` в окружении с зависимостями из `api/requirements.txt`. После изменений перезапусти API командой `docker compose restart api`.
4. Для показа с телефона укажи IPv4 ноутбука в `READ_FLAGS_BIND_IP`, адрес `http://IP:8000` в `NEXT_PUBLIC_API_URL` и `http://IP:3000` в `FRONTEND_ORIGIN`. После изменений настроек повтори сборку.
5. Для демонстрации интерфейса с моками включи `NEXT_PUBLIC_USE_MOCKS=true` и пересобери фронтенд. Оценки приёмки хранятся в `api/data/eval.csv`. Новый прогон `python api/scripts/eval.py` пишет в `api/data/eval-run.csv`.
