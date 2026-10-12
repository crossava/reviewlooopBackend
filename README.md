# ReviewLoop — backend

FastAPI + SQLAlchemy async (asyncpg) + PostgreSQL + Alembic.

## Запуск

```bash
poetry install
docker compose up -d --wait db      # Postgres 16 на localhost:5433
poetry run alembic upgrade head
poetry run uvicorn app.main:app --reload
```

Проверка: `GET http://localhost:8000/api/health` → `{"status": "ok", "database": "ok"}`.
Документация API: http://localhost:8000/docs

Настройки — переменные окружения или `.env` (образец — `.env.example`).

## Тесты и линтер

```bash
poetry run pytest -q
poetry run ruff check .
```

Тестам нужен запущенный контейнер `db`. Они сами создают базу `reviewloop_test`,
пересоздают в ней схему и накатывают миграции; каждый тест идёт в транзакции, которая откатывается.

## Миграции

```bash
poetry run alembic revision --autogenerate -m "описание"
poetry run alembic upgrade head
```

## Структура

`app/api` (HTTP) → `app/services` (use-cases) → `app/domain` + `app/repositories` → `app/models`.
Бизнес-логика живёт в `services/` и не зависит от HTTP.
