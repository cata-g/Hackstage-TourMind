"""Roles on the Tour Memory endpoints that had `TODO(#15)` (01 §4): reference upload and manual song starts.

Both are tour-manager only. The reference upload is multipart, which the shared permissions-matrix runner cannot
send, so every role is checked here against the real app; `performed` is also a row of the matrix (TC-ROL-04).
"""
import io
import uuid

import httpx
import numpy as np
import psycopg
import pytest
import soundfile as sf

from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.audio import SR
from tests.support.db import db_url, make_concert  # noqa: F401  (fixture)
from tests.support.session import member_headers

pytestmark = pytest.mark.integration

ROLES = ("tour_manager", "artist", "crew", "label", "photographer")


@pytest.fixture(scope="module")
def tour(db_url):
    """A concert and a song on one tour, a session per role on it, and a tour manager of another tour."""
    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)
        tour_id, = conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (concert,)).fetchone()
        song = conn.execute("INSERT INTO songs (tour_id, ref, title, duration_s, tempo) VALUES (%s, 'r', 'R', 30, 'up')"
                            " RETURNING id", (tour_id,)).fetchone()[0]
        other_tour, = conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (make_concert(conn),)).fetchone()
        return {"concert": concert, "song": str(song),
                "headers": {role: member_headers(conn, tour_id, role) for role in ROLES},
                "outsider": member_headers(conn, other_tour, "tour_manager")}


def _wav() -> bytes:
    buf = io.BytesIO()
    sf.write(buf, np.zeros(SR // 2, dtype=np.float32), SR, format="WAV")
    return buf.getvalue()


def _reference(api_url, tour, headers):
    return httpx.post(f"{api_url}/api/songs/{tour['song']}/reference", headers=headers, timeout=30,
                      files={"file": ("a.wav", _wav(), "audio/wav")})


def _performed(api_url, tour, headers):
    body = {"songs": [{"position": 1, "song_id": tour["song"], "start_t": 0}]}
    return httpx.put(f"{api_url}/api/concerts/{tour['concert']}/performed", headers=headers, json=body)


@pytest.mark.parametrize("role", ROLES)
def test_reference_upload_is_tour_manager_only(api_url, tour, role):
    status = _reference(api_url, tour, tour["headers"][role]).status_code
    assert status == (202 if role == "tour_manager" else 403), role


@pytest.mark.parametrize("role", ROLES)
def test_performed_is_tour_manager_only(api_url, tour, role):
    status = _performed(api_url, tour, tour["headers"][role]).status_code
    assert status == (200 if role == "tour_manager" else 403), role


def test_anonymous_requests_are_rejected(api_url, tour):
    assert _reference(api_url, tour, {}).status_code == 401
    assert _performed(api_url, tour, {}).status_code == 401


def test_a_manager_of_another_tour_learns_nothing(api_url, tour):
    # not a member of this tour: 404 like an unknown id, not 403 (no confirmation that the song/concert exists)
    assert _reference(api_url, tour, tour["outsider"]).status_code == 404
    assert _performed(api_url, tour, tour["outsider"]).status_code == 404


def test_unknown_song_is_404_for_a_manager(api_url, tour):
    resp = httpx.post(f"{api_url}/api/songs/{uuid.uuid4()}/reference", headers=tour["headers"]["tour_manager"],
                      files={"file": ("a.wav", _wav(), "audio/wav")})
    assert resp.status_code == 404
