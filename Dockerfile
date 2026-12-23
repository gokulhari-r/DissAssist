FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY templates/ templates/
COPY static/ static/
COPY utils/ utils/
RUN mkdir -p instance && tesseract --version && tesseract --list-langs
EXPOSE 10000
CMD ["sh", "-c", "exec gunicorn --workers 1 --threads 2 --timeout 60 --bind 0.0.0.0:${PORT:-10000} app:app"]
