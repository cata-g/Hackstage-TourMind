"""TC-TMI-27 · TMI-10, TMI-11 (P): one 30 s clip, pre-processing + sync + P0 signals, at most 60 s.

Run with `make perf` on the demo laptop and note the time in README (00 §11).
"""
import time

import psycopg
import pytest

from tests.integration.test_tc_tmi_13_14_16_18_placement import (  # noqa: F401  (fixtures and helpers)
    _mux_video_with_audio, _upload_and_ingest, concert_env)
from tests.support.audio import make_clip
from tests.support.db import db_url  # noqa: F401  (fixture)

pytestmark = [pytest.mark.perf, pytest.mark.integration]
LIMIT_S = 60


def test_tc_tmi_27_thirty_second_clip_under_a_minute(db_url, concert_env, capsys):
    clip_y = make_clip(concert_env["song1_y"], 20.0, 30.0, seed=3)
    data = _mux_video_with_audio(concert_env["tmp"] / "perf.mov", clip_y, duration_s=30.0)
    started = time.perf_counter()
    media = _upload_and_ingest(db_url, concert_env["mc"], concert_id=concert_env["concert"], data=data,
                               ext=".mov", filename="perf.mov")
    elapsed = time.perf_counter() - started
    with capsys.disabled():
        print(f"\nTC-TMI-27: 30 s clip ingested in {elapsed:.1f} s (limit {LIMIT_S} s)")
    assert media["status"] == "placed"
    with psycopg.connect(db_url) as conn:
        windows = conn.execute("SELECT count(*) FROM media_windows WHERE media_id = %s", (media["id"],)).fetchone()[0]
    assert windows == 15
    assert elapsed <= LIMIT_S
