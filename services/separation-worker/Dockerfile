FROM python:3.12-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libsndfile1 build-essential \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY services/api/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir "audio-separator[cpu]==0.49.1" \
    && apt-get purge -y --auto-remove build-essential \
    && rm -rf /var/lib/apt/lists/*
COPY services/api/app /app/app
COPY packages/audio_core /app/audio_core
ENV PYTHONPATH=/app
CMD ["celery", "-A", "app.tasks.celery", "worker", "--loglevel=INFO", "--concurrency=1", "-Q", "separation"]
