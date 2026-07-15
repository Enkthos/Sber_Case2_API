FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY app ./app
RUN pip install --no-cache-dir ".[dev]"

COPY tests ./tests
COPY alembic.ini ./
COPY alembic ./alembic
COPY entrypoint.sh ./

EXPOSE 8000

CMD ["sh", "entrypoint.sh"]
