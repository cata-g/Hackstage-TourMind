"""Rider Auditor jobs (PRD 21): `rider_extract` reads the rider PDF and stores its requirements (#35);
`rider_audit` compares them with a venue sheet, draws the stage plot (#36) and writes the email (#37)."""
import os

import psycopg
from llm import client_from_env
from tourmind_common.jobs import Job, register
from tourmind_common.storage import client_from_env as minio_from_env

from rider import audit, email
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


@register("rider_audit")
def rider_audit(job: Job) -> None:
    p = job.payload
    if not all(p.get(k) for k in ("rider_id", "concert_id", "venue_id")):
        raise ValueError("rider_audit needs rider_id, concert_id and venue_id")
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        try:
            audit_id = audit.run(conn, p["rider_id"], p["concert_id"], p["venue_id"])
        except Exception as exc:
            audit.record_failure(conn, p["rider_id"], p["concert_id"], p["venue_id"], f"{type(exc).__name__}: {exc}")
            raise
        # the email is a draft: if writing it fails the audit stays, and the page offers the template (21 §5.4)
        email.create(conn, audit_id, llm_client(), p.get("requested_by"))
