FROM python:3.12-slim

WORKDIR /srv/app

# System deps required by OpenCV / PyMuPDF / asyncpg
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libgl1 gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir \
    fastapi uvicorn[standard] sqlalchemy[asyncio] asyncpg psycopg2-binary \
    pgvector alembic python-multipart opencv-python-headless numpy \
    google-auth requests \
    -r requirements.txt

COPY app ./app
COPY scripts ./scripts
COPY migrations ./migrations
COPY alembic.ini ./

ENV PYTHONUNBUFFERED=1
EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
