"""TourMind API.

Skeleton only: the routers, DB session, MinIO helpers and job queue come in #4.
"""
from fastapi import FastAPI

app = FastAPI(title="TourMind API")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "api"}
