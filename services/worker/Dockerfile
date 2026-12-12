FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CONTRACTS_DIR=/contracts
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# packages/ and contracts/ come from compose `additional_contexts`
COPY --from=packages tourmind_common /packages/tourmind_common
COPY --from=packages llm /packages/llm
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt /packages/tourmind_common /packages/llm

COPY --from=contracts . /contracts
COPY . .

CMD ["python", "-m", "worker.main"]
