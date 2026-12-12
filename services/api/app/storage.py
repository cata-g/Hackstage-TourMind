"""MinIO access: presigned URLs (00 §11: 15 minutes) and object keys from 02 §4.

Keys contain only IDs, never names or emails; the link to a person exists only in the database.
"""
import re
from datetime import timedelta
from functools import lru_cache
from urllib.parse import urlparse
from uuid import UUID

from minio import Minio

from .config import Settings, get_settings

BUCKETS = ("raw", "derived", "reference", "documents", "renders", "assets")
# fixed region: the public client signs URLs offline, without asking MinIO for the bucket location
REGION = "us-east-1"
_EXT = re.compile(r"^\.[a-z0-9]{1,5}$")


@lru_cache
def _client(endpoint: str, access_key: str, secret_key: str) -> Minio:
    url = urlparse(endpoint)
    return Minio(url.netloc, access_key=access_key, secret_key=secret_key,
                 secure=url.scheme == "https", region=REGION)


def internal_client(settings: Settings | None = None) -> Minio:
    s = settings or get_settings()
    return _client(s.minio_endpoint, s.minio_root_user, s.minio_root_password)


def public_client(settings: Settings | None = None) -> Minio:
    """Signs URLs for the host phones and browsers can reach (MINIO_PUBLIC_ENDPOINT)."""
    s = settings or get_settings()
    return _client(s.minio_public_endpoint, s.minio_root_user, s.minio_root_password)


def _ttl(ttl: int | None, settings: Settings | None) -> timedelta:
    return timedelta(seconds=ttl or (settings or get_settings()).presign_ttl_seconds)


def presign_put(bucket: str, key: str, ttl: int | None = None, settings: Settings | None = None) -> str:
    """The content type is not signed: the real type is checked from the bytes after upload (10 §7)."""
    return public_client(settings).presigned_put_object(bucket, key, expires=_ttl(ttl, settings))


def presign_get(bucket: str, key: str, ttl: int | None = None, settings: Settings | None = None) -> str:
    return public_client(settings).presigned_get_object(bucket, key, expires=_ttl(ttl, settings))


# --- keys (02 §4) --------------------------------------------------------------

def _id(value) -> str:
    return str(UUID(str(value)))


def _ext(ext: str) -> str:
    ext = ext.lower() if ext.startswith(".") else f".{ext.lower()}"
    if not _EXT.match(ext):
        raise ValueError(f"bad extension: {ext!r}")
    return ext


def media_raw_key(concert_id, media_id, ext: str) -> str:
    return f"concerts/{_id(concert_id)}/media/{_id(media_id)}{_ext(ext)}"


def media_derived_key(concert_id, media_id, name: str) -> str:
    if name not in ("proxy.mp4", "audio.wav", "embeddings.npz"):
        raise ValueError(f"unknown derived file: {name!r}")
    return f"concerts/{_id(concert_id)}/media/{_id(media_id)}/{name}"


def media_thumb_key(concert_id, media_id, n: int) -> str:
    return f"concerts/{_id(concert_id)}/media/{_id(media_id)}/thumbs/{int(n)}.jpg"


def song_reference_key(tour_id, song_id) -> str:
    return f"tours/{_id(tour_id)}/songs/{_id(song_id)}.wav"


def song_analysis_key(tour_id, song_id) -> str:
    return f"tours/{_id(tour_id)}/songs/{_id(song_id)}.analysis.json"


def document_key(tour_id, document_id, ext: str) -> str:
    return f"tours/{_id(tour_id)}/docs/{_id(document_id)}{_ext(ext)}"


def render_key(concert_id, render_id, ext: str) -> str:
    return f"concerts/{_id(concert_id)}/renders/{_id(render_id)}{_ext(ext)}"


def cut_key(concert_id, edl_id, n: int) -> str:
    return f"concerts/{_id(concert_id)}/cuts/{_id(edl_id)}/{int(n)}.mp4"


def tour_asset_key(tour_id, name: str) -> str:
    if "/" in name or ".." in name:
        raise ValueError(f"bad asset name: {name!r}")
    return f"tours/{_id(tour_id)}/assets/{name}"


def venue_layout_key(venue_id) -> str:
    return f"venues/{_id(venue_id)}/layout.svg"
