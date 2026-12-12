"""#4: presigned URLs (00 §11: valid 15 minutes, signed for the public endpoint)."""
import os
import uuid
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app import storage
from app.config import Settings

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def settings():
    endpoint = os.environ.get("MINIO_ENDPOINT", "http://localhost:9000")
    s = Settings(minio_endpoint=endpoint, minio_public_endpoint=os.environ.get("MINIO_PUBLIC_ENDPOINT", endpoint),
                 minio_root_user=os.environ.get("MINIO_ROOT_USER", "tourmind"),
                 minio_root_password=os.environ.get("MINIO_ROOT_PASSWORD", "tourmind-secret"))
    client = storage.internal_client(s)
    if not client.bucket_exists("raw"):
        client.make_bucket("raw")
    return s


def _expires(url: str) -> int:
    return int(parse_qs(urlparse(url).query)["X-Amz-Expires"][0])


def test_presigned_put_then_get(settings):
    key = storage.media_raw_key(uuid.uuid4(), uuid.uuid4(), ".txt")
    put_url = storage.presign_put("raw", key, ttl=60, settings=settings)
    assert _expires(put_url) == 60
    assert httpx.put(put_url, content=b"hello").status_code == 200

    get_url = storage.presign_get("raw", key, ttl=120, settings=settings)
    assert _expires(get_url) == 120
    assert urlparse(get_url).netloc == urlparse(settings.minio_public_endpoint).netloc
    r = httpx.get(get_url)
    assert r.status_code == 200 and r.content == b"hello"

    storage.internal_client(settings).remove_object("raw", key)


def test_default_ttl_is_15_minutes(settings):
    assert _expires(storage.presign_get("raw", "x", settings=settings)) == 900
