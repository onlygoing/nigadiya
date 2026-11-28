# nigadiya

DevOps-ветка: бэкенд и фронтенд собраны вместе, CI/CD настроен в GitHub Actions.

## Структура

- `backend/` — FastAPI-сервис (исходник: ветка `feature/web-backend`).
- `frontend/` — React/Vite-интерфейс (исходник: ветка `frontend/zakupka-check`).
- `.github/workflows/ci.yml` — тесты бэкенда, сборка фронтенда, проверка сборки Docker-образов.
- `.github/workflows/cd.yml` — публикация образов в GitHub Container Registry (GHCR).
- `docker-compose.yml` — локальный запуск обоих сервисов.

## Локальный запуск

```bash
cp .env.example .env   # ключ можно оставить пустым — будет демо-режим
docker compose up --build
```

- Фронтенд: http://localhost:8080
- Бэкенд: http://localhost:8000/health

Адрес бэкенда в интерфейсе по умолчанию `http://127.0.0.1:8000`; его можно изменить в поле API Base на странице.

## Разработка без Docker

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
uvicorn app.main:app --reload

cd ../frontend
npm ci
npm run build
npm run dev
```

## CI/CD

CI запускается на push в `main`/`devops`, на любом pull request и вручную (`workflow_dispatch`).
CD публикует образы в GHCR на push в `main`/`devops`, по тегу `v*` и вручную.

Образы: `ghcr.io/<владелец>/nigadiya-backend` и `ghcr.io/<владелец>/nigadiya-frontend`.
Права на публикацию — `GITHUB_TOKEN` с `packages: write`, дополнительные секреты не нужны.

Переменные окружения бэкенда описаны в `.env.example`; значения в репозиторий не коммитятся.
