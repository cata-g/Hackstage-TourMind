"""MinIO access: presigned URLs (00 §11: 15 minutes). Object keys (02 §4) live in tourmind_common.keys."""
from datetime import timedelta
from functools import lru_cache
from urllib.parse import urlparse

from minio import Minio
from tourmind_common.keys import (  # noqa: F401  (re-exported: app.storage.<key>)
    BUCKETS, cut_key, document_key, media_derived_key, media_raw_key, media_thumb_key, media_thumbs_prefix,
    render_key, song_analysis_key, song_reference_key, song_sections_key, song_sync_key, tour_asset_key,
    venue_layout_key)

from .config import Settings, get_settings

# fixed region: the public client signs URLs offline, without asking MinIO for the bucket location
REGION = "us-east-1"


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
