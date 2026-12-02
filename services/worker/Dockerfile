FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY services/api/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/api/app /app/app
CMD ["celery", "-A", "app.tasks.celery", "worker", "--loglevel=INFO", "--concurrency=2"]
