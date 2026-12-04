FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --system --uid 10001 --home /app fra
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[postgres,s3]"

USER fra
# Sem core dumps: o processo manipula chaves privadas em memória.
CMD ["sh", "-c", "ulimit -c 0 && exec fra worker"]
