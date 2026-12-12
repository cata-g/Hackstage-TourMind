"""Show Report jobs (PRD 20): `report_generate` builds and stores the report (#32)."""
import os

import psycopg
from tourmind_common.jobs import Job, register

from reports.generate import generate


@register("report_generate")
def report_generate(job: Job) -> None:
    concert_id = job.concert_id or job.payload.get("concert_id")
    if not concert_id:
        raise ValueError("report_generate needs a concert_id")
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        generate(conn, str(concert_id))
