"""Tour Radar jobs (PRD 23): `radar_proposals` runs the proposals graph (#45)."""
import os
from datetime import date

import psycopg
from llm import client_from_env
from tourmind_common.clock import today as clock_today
from tourmind_common.jobs import Job, register

from radar.proposals import run_radar_proposals


def llm_client():
    """The shared client (#5) from `.env`; None without credentials: the setlist is rule-based, the post a template."""
    return client_from_env()


def handle_radar_proposals(job: Job, conninfo: str | None = None, llm=None) -> dict:
    payload = job.payload
    today = date.fromisoformat(payload["today"]) if payload.get("today") else clock_today()
    with psycopg.connect(conninfo or os.environ["DATABASE_URL"], autocommit=True) as conn:
        state = run_radar_proposals(conn, payload["concert_id"], today=today, trigger=payload.get("trigger", "manual"),
                                    llm=llm if llm is not None else llm_client(),
                                    requested_by=payload.get("requested_by"))
    return state["approval_ids"]


@register("radar_proposals")
def radar_proposals(job: Job) -> None:
    handle_radar_proposals(job)
