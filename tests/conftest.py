import os
from urllib.parse import urlparse

import pytest
from minio import Minio


@pytest.fixture(scope="session")
def minio_endpoint() -> str:
    return os.environ.get("MINIO_ENDPOINT", "http://localhost:9000")


@pytest.fixture(scope="session")
def minio_client(minio_endpoint) -> Minio:
    url = urlparse(minio_endpoint)
    return Minio(
        url.netloc,
        access_key=os.environ.get("MINIO_ROOT_USER", "tourmind"),
        secret_key=os.environ.get("MINIO_ROOT_PASSWORD", "tourmind-secret"),
        secure=url.scheme == "https",
    )
