"""Rider Auditor jobs (PRD 21): `rider_extract` reads the rider PDF and stores its requirements (#35)."""
import os

import psycopg
from llm import client_from_env
from tourmind_common.jobs import Job, register
from tourmind_common.storage import client_from_env as minio_from_env

from rider.extract import extract, save


def llm_client():
    """The shared client (#5) from `.env`; None without credentials: the rule-based extraction runs instead."""
    return client_from_env()


def read_document(storage_key: str) -> bytes:
    response = minio_from_env().get_object("documents", storage_key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


@register("rider_extract")
def rider_extract(job: Job) -> None:
    rider_id = job.payload.get("rider_id")
    if not rider_id:
        raise ValueError("rider_extract needs a rider_id")
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        row = conn.execute("SELECT d.storage_key FROM riders r JOIN documents d ON d.id = r.document_id"
                           " WHERE r.id = %s", (rider_id,)).fetchone()
        if row is None:
            raise ValueError(f"rider {rider_id} not found")
        save(conn, rider_id, extract(read_document(row[0]), llm_client()))
