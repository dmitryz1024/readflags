# Read Flags

1. При первом запуске скопируй `.env.example` в `.env`. Впиши ключ в `GIGACHAT_CREDENTIALS` и контакт команды в `NEXT_PUBLIC_PRIVACY_EMAIL`. Без ключа текст разбирается по ключевым словам.
2. Запусти `docker compose up --build` и открой [сайт](http://127.0.0.1:3000) или [статистику](http://127.0.0.1:3000/stats). API доступен [на порту 8000](http://127.0.0.1:8000/docs). Статистика хранится в томе SQLite.
3. В каталоге уже подтверждены 108 книг. Для проверки новых карточек используй `python api/scripts/build_catalog.py --review` в окружении с зависимостями из `api/requirements.txt`. После изменений перезапусти API командой `docker compose restart api`.
4. Для показа с телефона укажи IPv4 ноутбука в `READ_FLAGS_BIND_IP`, адрес `http://IP:8000` в `NEXT_PUBLIC_API_URL` и `http://IP:3000` в `FRONTEND_ORIGIN`. После изменений настроек повтори сборку. На ноутбуке тоже открывай `http://IP:3000`: адрес API зашит в сборку, и с `127.0.0.1:3000` браузер не пройдёт CORS. Несколько адресов в `FRONTEND_ORIGIN` пиши через запятую.
5. Для демонстрации интерфейса с моками включи `NEXT_PUBLIC_USE_MOCKS=true` и пересобери фронтенд. Оценки приёмки хранятся в `api/data/eval.csv`. Новый прогон `python api/scripts/eval.py` пишет в `api/data/eval-run.csv`.
6. Собери образы заранее, пока есть интернет: `docker compose build`. На защите хватит `docker compose up`. Шрифты лежат в пакетах `@fontsource`, сеть им не нужна.
7. Дизайн-система — в [docs/DESIGN.md](docs/DESIGN.md), код-ревью перед защитой — в [docs/REVIEW.md](docs/REVIEW.md), скриншоты до и после — в [docs/screenshots](docs/screenshots).
