"""Job `recompute_reactions` (10 §10, TMI-11): rebuilds `reaction_timeline` and `reactions` for a concert."""
from __future__ import annotations

import json
import logging
import os

import psycopg
from tourmind_common.jobs import Job, register

from worker.memory import reactions as rx

log = logging.getLogger("worker.reactions")

# Placed media only. Hidden media stay in the statistics: the crowd's behaviour happened (01 §7).
_WINDOWS = """
SELECT w.media_id, coalesce(m.fan_id, m.user_id, m.id)::text, m.type = 'video', w.concert_t0,
       w.crowd_volume, w.singing, w.motion
FROM media_windows w JOIN media m ON m.id = w.media_id
WHERE w.concert_id = %s AND m.status = 'placed' AND w.concert_t0 IS NOT NULL
"""


def load(conn: psycopg.Connection, concert_id: str) -> tuple[list[rx.MediaWindow], list[rx.PerformedSong]]:
    performed = [rx.PerformedSong(str(r[0]), float(r[1]), float(r[2])) for r in conn.execute(
        "SELECT song_id, start_t, end_t FROM setlist_performed"
        " WHERE concert_id = %s AND start_t IS NOT NULL AND end_t IS NOT NULL ORDER BY position", (concert_id,))]
    windows = [rx.MediaWindow(media_id=str(r[0]), participant=r[1], is_video=r[2], concert_t0=float(r[3]),
                              crowd_volume=r[4], singing=r[5], motion=r[6])
               for r in conn.execute(_WINDOWS, (concert_id,))]
    return windows, performed


def store(conn: psycopg.Connection, concert_id: str, timeline: list[rx.TimelineRow],
          reactions: list[rx.ReactionRow]) -> None:
    conn.execute("DELETE FROM reaction_timeline WHERE concert_id = %s", (concert_id,))
    conn.execute("DELETE FROM reactions WHERE concert_id = %s", (concert_id,))
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO reaction_timeline (concert_id, t, song_id, reaction, volume, singing, density, motion,
                                              n_sources, confidence)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [(concert_id, r.t, r.song_id, r.reaction, r.volume, r.singing, r.density, r.motion, r.n_sources,
              r.confidence) for r in timeline])
        cur.executemany(
            """INSERT INTO reactions (concert_id, song_id, mean, peak, t_peak, n_clips, n_users, insufficient)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            [(concert_id, r.song_id, r.mean, r.peak, r.t_peak, r.n_clips, r.n_users, r.insufficient)
             for r in reactions])


def recompute(conn: psycopg.Connection, concert_id: str) -> tuple[int, int]:
    """Returns (timeline rows, song rows). Demonstrative concerts keep the reactions from the seed (10 §10.2)."""
    row = conn.execute("SELECT data_label FROM concerts WHERE id = %s", (concert_id,)).fetchone()
    if row is None:
        raise ValueError(f"concert {concert_id} not found")
    if row[0] == "demonstrativ":
        log.info(json.dumps({"event": "reactions_skipped", "concert_id": concert_id, "reason": "demonstrativ"}))
        return 0, 0
    windows, performed = load(conn, concert_id)
    timeline = rx.compute_timeline(windows, performed)
    reactions = rx.compute_reactions(timeline, windows, performed)
    with conn.transaction():
        store(conn, concert_id, timeline, reactions)
    return len(timeline), len(reactions)


@register("recompute_reactions")
def recompute_reactions(job: Job) -> None:
    if not job.concert_id:
        raise ValueError("recompute_reactions needs a concert_id")
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        recompute(conn, str(job.concert_id))
