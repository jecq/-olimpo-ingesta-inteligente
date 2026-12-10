FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN useradd -m -u 1000 appuser

COPY v2/requirements.txt /app/v2/requirements.txt
RUN pip install --no-cache-dir -r /app/v2/requirements.txt

COPY v2 /app/v2
COPY schemas/v2 /app/schemas/v2

RUN sed -i 's/\r$//' /app/v2/deploy/scripts/start_api.sh \
    && chmod +x /app/v2/deploy/scripts/start_api.sh \
    && chown -R appuser:appuser /app

USER appuser
EXPOSE 8000

CMD ["/app/v2/deploy/scripts/start_api.sh"]
