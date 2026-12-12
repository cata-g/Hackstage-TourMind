"""Applies contracts/db/migrations/*.sql in name order, each in its own transaction.

Applied versions are recorded in schema_migrations (runner bookkeeping, not part of 02 §3), so reruns are no-ops.
Usage: python scripts/migrate.py  (reads DATABASE_URL)
"""
import os
import sys
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "contracts" / "db" / "migrations"
DEFAULT_URL = "postgresql://tourmind:tourmind@localhost:5432/tourmind"


def migrate(database_url: str | None = None) -> list[str]:
    """Returns the versions applied by this run."""
    applied_now = []
    with psycopg.connect(database_url or os.environ.get("DATABASE_URL", DEFAULT_URL), autocommit=True) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        done = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = path.stem
            if version in done:
                continue
            with conn.transaction():
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            applied_now.append(version)
    return applied_now


def main() -> int:
    applied = migrate()
    print(f"applied: {', '.join(applied)}" if applied else "database is up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
