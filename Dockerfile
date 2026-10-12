FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    POETRY_NO_INTERACTION=1

WORKDIR /app

RUN pip install "poetry>=2.0,<3.0"

COPY pyproject.toml poetry.lock ./
RUN poetry install --only main --no-root

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY docker-entrypoint.sh ./

# Загруженные работы и голосовые отзывы; в compose сюда подключён том.
RUN mkdir -p /data/uploads && chmod +x docker-entrypoint.sh
ENV UPLOAD_DIR=/data/uploads

EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
