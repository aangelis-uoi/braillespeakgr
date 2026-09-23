FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY braille_engine.py .
COPY ocr_module.py .
COPY tts_module.py .
COPY index.html .
COPY manifest.json .
COPY service-worker.js .
COPY static/ ./static/

ENV PORT=8080
EXPOSE 8080

CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 120 app:app
