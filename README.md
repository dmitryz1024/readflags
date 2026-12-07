# Read Flags

1. Скопируй настройки командой `cp .env.example .env`. Для моков оставь значения пустыми.
2. Запусти `docker compose up --build` и открой [демо](http://127.0.0.1:3000) или [статистику](http://127.0.0.1:3000/stats). Для показа с телефона в той же сети укажи локальный IPv4 ноутбука в `READ_FLAGS_BIND_IP` и открой этот адрес на порту 3000.
3. Для интеграции Дмитрий добавляет `api/Dockerfile`, в котором FastAPI слушает `0.0.0.0:8000`.
4. В `.env` укажи `NEXT_PUBLIC_USE_MOCKS=false`, `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000`, рабочий адрес команды в `NEXT_PUBLIC_PRIVACY_EMAIL` и ключ в `GIGACHAT_CREDENTIALS`. Для доступа с телефона замени `127.0.0.1` на `READ_FLAGS_BIND_IP` в адресе API. Суффикс `/api` добавляет фронтенд.
5. Запусти `docker compose --profile integration up --build`. После изменения `NEXT_PUBLIC_*` используй `--build`, чтобы пересобрать фронтенд.
