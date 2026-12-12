"""Job `montage_tour` (11 §3, #30): the official results of a concert, each built and rendered on its own."""
from __future__ import annotations

import json
import logging
import os

import psycopg
from llm import client_from_env
from tourmind_common.clock import today
from tourmind_common.jobs import Job, register
from tourmind_common.storage import client_from_env as minio_from_env

from montage.pipeline import make_result, next_concert
from worker.handlers.reactions import recompute

log = logging.getLogger("worker.montage")

OFFICIAL_KINDS = ("aftermovie", "teaser")


def run_montage_tour(conn: psycopg.Connection, mc, *, concert_id: str, kinds: list[str], render_ids: dict[str, str],
                     target_concert_id: str | None, llm, variant: str = "default") -> dict[str, str]:
    """{kind: 'ready' | reason}. A failed result does not stop the others (11 §4)."""
    recompute(conn, concert_id)  # 11 §3: reactions are recomputed before the montage (demo concerts are skipped)
    target = target_concert_id or next_concert(conn, concert_id, today())
    outcome: dict[str, str] = {}
    for kind in kinds:
        try:
            make_result(conn, mc, concert_id=concert_id, kind=kind, llm=llm, render_id=render_ids.get(kind),
                        target_concert_id=target if kind == "teaser" else None,
                        variant=variant if kind == "aftermovie" else "default")
            outcome[kind] = "ready"
        except Exception as exc:  # recorded on the render row by make_result
            outcome[kind] = getattr(exc, "reason", None) or f"{type(exc).__name__}: {exc}"
            log.warning(json.dumps({"event": "montage_failed", "concert_id": concert_id, "kind": kind,
                                    "reason": outcome[kind]}))
    return outcome


@register("montage_tour")
def montage_tour(job: Job) -> None:
    kinds = [k for k in job.payload.get("kinds", []) if k in OFFICIAL_KINDS]
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        outcome = run_montage_tour(conn, minio_from_env(), concert_id=str(job.concert_id), kinds=kinds,
                                   render_ids=job.payload.get("render_ids", {}),
                                   target_concert_id=job.payload.get("target_concert_id"), llm=client_from_env(),
                                   variant=job.payload.get("variant", "default"))
    if kinds and all(v != "ready" for v in outcome.values()):
        raise RuntimeError("no result could be made: " + "; ".join(f"{k}: {v}" for k, v in outcome.items()))
