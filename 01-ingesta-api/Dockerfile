FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MODELS_DIR=/app/models \
    PORT=7860

WORKDIR /app

# Librerías de sistema mínimas para opencv-contrib-python-headless y Pillow
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Usuario no-root UID 1000 requerido por Hugging Face Spaces (compatible con Railway/Render/Cloud Run)
RUN useradd -m -u 1000 user

COPY --chown=user:user . .

RUN mkdir -p /app/data /app/static/cards /app/static/crops /app/models \
    && python -c "import urllib.request; urllib.request.urlretrieve('https://github.com/Saafke/FSRCNN_Tensorflow/raw/master/models/FSRCNN_x2.pb', '/app/models/FSRCNN_x2.pb')" || true \
    && chown -R user:user /app

USER user

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
