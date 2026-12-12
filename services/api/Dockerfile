FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CONTRACTS_DIR=/contracts
WORKDIR /app

# packages/ and contracts/ come from compose `additional_contexts`
COPY --from=packages tourmind_common /packages/tourmind_common
COPY --from=packages llm /packages/llm
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt /packages/tourmind_common /packages/llm

COPY --from=contracts . /contracts
COPY . .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
