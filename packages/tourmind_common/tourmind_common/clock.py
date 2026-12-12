"""`today()` that honors TODAY_OVERRIDE, so demo data matches the case study (00 §11)."""
import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

DEFAULT_TZ = "Europe/Bucharest"


def today(override: str | None = None, tz: str | None = None) -> date:
    if override is None:
        override = os.environ.get("TODAY_OVERRIDE", "")
    if override.strip():
        return date.fromisoformat(override.strip())
    return datetime.now(ZoneInfo(tz or os.environ.get("TZ_DEFAULT") or DEFAULT_TZ)).date()
