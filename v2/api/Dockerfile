FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN useradd -m -u 1000 appuser

COPY v2/requirements.txt /app/v2/requirements.txt
RUN pip install --no-cache-dir -r /app/v2/requirements.txt

COPY v2 /app/v2
COPY schemas/v2 /app/schemas/v2

USER appuser
EXPOSE 8000

CMD ["uvicorn", "v2.main:app", "--host", "0.0.0.0", "--port", "8000"]
