"""`db_url` fixture: a throwaway database with the schema applied, dropped after the test module."""
import os
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "contracts" / "db" / "migrations"


def base_url() -> str:
    return os.environ.get("DATABASE_URL", "postgresql://tourmind:tourmind@localhost:5432/tourmind")


def apply_schema(conn: psycopg.Connection) -> None:
    for f in sorted(MIGRATIONS.glob("*.sql")):
        conn.execute(f.read_text(encoding="utf-8"))


def make_concert(conn: psycopg.Connection) -> str:
    """Inserts a minimal tour + venue + concert (jobs.concert_id is a foreign key) and returns the concert id."""
    tour = conn.execute("INSERT INTO tours (name, artist_name) VALUES ('Test', 'Test') RETURNING id").fetchone()[0]
    venue = conn.execute(
        "INSERT INTO venues (name, city, capacity_total, data_label) VALUES ('Test', 'Test', 100, 'demonstrativ') RETURNING id"
    ).fetchone()[0]
    concert = conn.execute(
        "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, data_label)"
        " VALUES (%s, %s, %s, '2027-02-27', '21:00', 'planned', 'demonstrativ') RETURNING id",
        (tour, venue, f"test-{uuid.uuid4().hex[:8]}"),
    ).fetchone()[0]
    return str(concert)


@pytest.fixture(scope="module")
def db_url():
    name = f"tourmind_t_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(base_url(), autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = make_conninfo(base_url(), dbname=name)
    try:
        with psycopg.connect(url, autocommit=True) as conn:
            apply_schema(conn)
        yield url
    finally:
        with psycopg.connect(base_url(), autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
