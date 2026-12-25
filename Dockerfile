FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    HOME=/tmp \
    HOST=0.0.0.0 \
    PORT=5001 \
    DOCOS_ISOLATE_PROCESSING=1 \
    DOCOS_PROCESSOR_LIMITS=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice-writer libreoffice-impress ocrmypdf tesseract-ocr tesseract-ocr-eng tesseract-ocr-nep \
    && useradd --create-home --shell /usr/sbin/nologin appuser \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 5001

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '5001') + '/health', timeout=3)" || exit 1

USER appuser

CMD ["gunicorn", "--config", "gunicorn.conf.py", "app:app"]
