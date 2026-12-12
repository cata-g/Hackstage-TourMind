"""Dev tool: from a folder of local clips to an aftermovie MP4, through the real stack (`make up`).

    python scripts/dev_aftermovie.py --song path/to/song.mp3 --clips path/to/clips --out aftermovie.mp4

The song is the studio recording the clips were filmed on (clips are placed by matching their sound to it). Until
the seed exists (#14) the tour, concert, song and a tour manager account are created directly in the database; every
other step goes through the API (reference upload, presigned uploads, POST /outputs) and the worker, exactly as in
production. The render is fetched from MinIO.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import date
from pathlib import Path

import httpx
import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "services" / "api"), str(ROOT / "packages" / "tourmind_common")]

from app.deps.permissions import hash_password  # noqa: E402
from tourmind_common.storage import client  # noqa: E402

MEDIA_EXT = {".mp4", ".mov", ".jpg", ".jpeg", ".heic", ".png"}
PASSWORD = "dev-aftermovie"


def ffmpeg_bin(name: str) -> str:
    return os.environ.get(f"{name.upper()}_BIN") or name


def to_wav(src: Path, dst: Path) -> float:
    subprocess.run([ffmpeg_bin("ffmpeg"), "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "22050", str(dst)],
                   check=True)
    out = subprocess.run([ffmpeg_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json",
                          str(dst)], check=True, capture_output=True, text=True)
    return float(json.loads(out.stdout)["format"]["duration"])


def wait(what: str, check, timeout_s: float, every: float = 2.0):
    started = time.monotonic()
    while True:
        value = check()
        if value:
            return value
        if time.monotonic() - started > timeout_s:
            sys.exit(f"timeout after {timeout_s:.0f} s waiting for {what}")
        time.sleep(every)


def setup(conn, title: str, duration_s: float) -> dict:
    tour = conn.execute("INSERT INTO tours (name, artist_name) VALUES ('Dev', 'Artist') RETURNING id").fetchone()[0]
    venue = conn.execute("INSERT INTO venues (name, city, capacity_total, data_label) VALUES ('Sala dev', 'București',"
                         " 500, 'real') RETURNING id").fetchone()[0]
    concert = conn.execute(
        "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, uploads_open, data_label)"
        " VALUES (%s, %s, %s, %s, '20:00', 'done', true, 'real') RETURNING id",
        (tour, venue, f"dev-{uuid.uuid4().hex[:6]}", date.today())).fetchone()[0]
    song = conn.execute("INSERT INTO songs (tour_id, ref, title, duration_s, tempo) VALUES (%s, 'song', %s, %s, 'up')"
                        " RETURNING id", (tour, title, duration_s)).fetchone()[0]
    conn.execute("UPDATE tours SET aftermovie_song_id = %s WHERE id = %s", (song, tour))
    conn.execute("INSERT INTO setlist (concert_id, position, song_id, is_encore) VALUES (%s, 1, %s, false)",
                 (concert, song))
    email = f"tm-{uuid.uuid4().hex[:6]}@tourmind.dev"
    user = conn.execute("INSERT INTO users (email, name, password_hash) VALUES (%s, 'Dev TM', %s) RETURNING id",
                        (email, hash_password(PASSWORD))).fetchone()[0]
    conn.execute("INSERT INTO tour_members (tour_id, user_id, role) VALUES (%s, %s, 'tour_manager')", (tour, user))
    return {"tour": str(tour), "concert": str(concert), "song": str(song), "email": email}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--song", required=True, type=Path, help="studio recording (any format ffmpeg reads)")
    ap.add_argument("--clips", required=True, type=Path, help="folder with clips and photos of that song")
    ap.add_argument("--out", type=Path, default=Path("aftermovie.mp4"))
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--db", default=os.environ.get("DATABASE_URL", "postgresql://tourmind:tourmind@localhost:5432/tourmind"))
    ap.add_argument("--minio", default=os.environ.get("MINIO_ENDPOINT", "http://localhost:9000"))
    ap.add_argument("--kinds", default="aftermovie", help="aftermovie, teaser or both, comma separated")
    args = ap.parse_args()

    files = sorted(p for p in args.clips.iterdir() if p.suffix.lower() in MEDIA_EXT)
    if not files:
        sys.exit(f"no media in {args.clips} ({', '.join(sorted(MEDIA_EXT))})")
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "song.wav"
        duration = to_wav(args.song, wav)
        with psycopg.connect(args.db, autocommit=True) as conn:
            ids = setup(conn, args.song.stem, duration)
        print(f"concert {ids['concert']} · song {duration:.0f} s · {len(files)} files")

        http = httpx.Client(base_url=args.api, timeout=120)
        login = http.post("/api/auth/login", json={"email": ids["email"], "password": PASSWORD})
        login.raise_for_status()
        # the session cookie is Secure: send it by hand over plain http on localhost
        cookie = login.headers["set-cookie"].split(";", 1)[0]
        auth = {"Cookie": cookie}

        with wav.open("rb") as f:
            r = http.post(f"/api/songs/{ids['song']}/reference", headers=auth,
                          files={"file": ("song.wav", f, "audio/wav")})
        r.raise_for_status()
        with psycopg.connect(args.db, autocommit=True) as conn:
            wait("the song analysis", lambda: conn.execute(
                "SELECT analysis_key FROM songs WHERE id = %s", (ids["song"],)).fetchone()[0], 600)
        print("song analysed")

        for path in files:
            mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            r = http.post("/api/uploads/presign", headers=auth, json={
                "concert_id": ids["concert"], "filename": path.name, "mime": mime, "size": path.stat().st_size})
            r.raise_for_status()
            up = r.json()
            with path.open("rb") as f:
                httpx.put(up["put_url"], content=f.read(), timeout=600).raise_for_status()
            http.post(f"/api/media/{up['media_id']}/complete", headers=auth).raise_for_status()
            print(f"  uploaded {path.name}")

        with psycopg.connect(args.db, autocommit=True) as conn:
            wait("processing", lambda: conn.execute(
                "SELECT count(*) = 0 FROM media WHERE concert_id = %s AND status IN ('uploaded', 'processing')",
                (ids["concert"],)).fetchone()[0], 1800, 3)
            for name, status, error, conf in conn.execute(
                    "SELECT original_filename, status, error, sync_confidence FROM media WHERE concert_id = %s"
                    " ORDER BY original_filename", (ids["concert"],)):
                print(f"  {name}: {status}" + (f" ({error})" if error else "")
                      + (f" sync {conf:.2f}" if conf is not None else ""))

        r = http.post(f"/api/concerts/{ids['concert']}/outputs", headers=auth,
                      json={"kinds": [k.strip() for k in args.kinds.split(",") if k.strip()]})
        r.raise_for_status()
        renders = r.json()["renders"]
        print(f"montage queued: {renders}")
        with psycopg.connect(args.db, autocommit=True) as conn:
            for kind, rid in renders.items():
                status, error, key = wait(f"the {kind} render", lambda rid=rid: (lambda row: row if row[0] in (
                    "draft", "ready", "failed") else None)(conn.execute(
                        "SELECT status, error, storage_key FROM renders WHERE id = %s", (rid,)).fetchone()), 3600, 5)
                if status == "failed":
                    print(f"{kind}: FAILED · {error}")
                    continue
                out = args.out if len(renders) == 1 else args.out.with_name(f"{args.out.stem}_{kind}{args.out.suffix}")
                user = os.environ.get("MINIO_ROOT_USER", "tourmind")
                secret = os.environ.get("MINIO_ROOT_PASSWORD", "tourmind-secret")
                client(args.minio, user, secret).fget_object("renders", key, str(out))
                print(f"{kind}: {out.resolve()}")


if __name__ == "__main__":
    main()
