FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir minio==7.2.15

WORKDIR /app
COPY init_buckets.py .

CMD ["python", "init_buckets.py"]
