from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.config import Settings
from tourmind_common.clock import today


def test_today_honors_override(monkeypatch):
    monkeypatch.setenv("TODAY_OVERRIDE", "2027-02-28")
    assert today() == date(2027, 2, 28)


def test_today_without_override_is_local_date(monkeypatch):
    monkeypatch.delenv("TODAY_OVERRIDE", raising=False)
    assert today() == datetime.now(ZoneInfo("Europe/Bucharest")).date()


def test_settings_today(monkeypatch):
    monkeypatch.delenv("TODAY_OVERRIDE", raising=False)
    assert Settings(today_override="2027-02-28").today() == date(2027, 2, 28)
    assert Settings(today_override="").today_override is None
    assert Settings(today_override="").today() == datetime.now(ZoneInfo("Europe/Bucharest")).date()
