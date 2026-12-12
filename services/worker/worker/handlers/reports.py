"""Show Report jobs (PRD 20): `report_generate` builds and stores the report (#32) with its summary (#33)."""
import os

import psycopg
from llm import client_from_env
from tourmind_common.jobs import Job, register

from reports.generate import generate
from reports.summary import summarizer


def llm_client():
    """The shared client (#5) from `.env`; None without credentials: the summary is the fixed template."""
    return client_from_env()


@register("report_generate")
def report_generate(job: Job) -> None:
    concert_id = job.concert_id or job.payload.get("concert_id")
    if not concert_id:
        raise ValueError("report_generate needs a concert_id")
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        generate(conn, str(concert_id), summarize=summarizer(llm_client()))
