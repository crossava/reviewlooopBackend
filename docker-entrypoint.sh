#!/bin/sh
# Накатить миграции и запустить API. Ошибка миграции останавливает контейнер.
set -e

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
