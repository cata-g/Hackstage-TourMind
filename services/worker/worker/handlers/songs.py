"""Job `analyze_song` (10 §5): reference WAV → analysis.json + sync features, once per song."""
import io
import json
import os
import tempfile

import librosa
import psycopg
from minio.error import S3Error
from tourmind_common import keys
from tourmind_common.jobs import Job, register
from tourmind_common.storage import client_from_env

from worker.memory.features import SR, features
from worker.memory.songs import analyze


def _read_json(mc, bucket: str, key: str) -> dict | None:
    try:
        resp = mc.get_object(bucket, key)
    except S3Error as exc:
        if exc.code == "NoSuchKey":
            return None
        raise
    try:
        return json.loads(resp.read())
    finally:
        resp.close()
        resp.release_conn()


def _put(mc, bucket: str, key: str, data: bytes, content_type: str) -> None:
    mc.put_object(bucket, key, io.BytesIO(data), length=len(data), content_type=content_type)


@register("analyze_song")
def analyze_song(job: Job) -> None:
    song_id = job.payload["song_id"]
    mc = client_from_env()
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        row = conn.execute("SELECT tour_id, reference_audio_key FROM songs WHERE id = %s", (song_id,)).fetchone()
        if row is None:
            raise ValueError(f"song {song_id} not found")
        tour_id, audio_key = row
        if not audio_key:
            raise ValueError(f"song {song_id} has no reference audio")

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "reference.wav")
            mc.fget_object("reference", audio_key, path)
            y, _ = librosa.load(path, sr=SR, mono=True)  # WAV mono 22.05 kHz (10 §5 step 1)
            manual = _read_json(mc, "reference", keys.song_sections_key(tour_id, song_id))
            analysis = analyze(y, manual=manual, audio_path=path)

            sync_path = os.path.join(tmp, "sync.npz")
            features(y).save(sync_path)
            mc.fput_object("reference", keys.song_sync_key(tour_id, song_id), sync_path,
                           content_type="application/octet-stream")

        analysis_key = keys.song_analysis_key(tour_id, song_id)
        _put(mc, "reference", analysis_key, json.dumps(analysis).encode(), "application/json")
        conn.execute("UPDATE songs SET bpm = %s, analysis_key = %s, sections_source = %s WHERE id = %s",
                     (analysis["bpm"], analysis_key, analysis["sections_source"], song_id))
