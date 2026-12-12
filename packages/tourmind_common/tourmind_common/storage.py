"""MinIO client for workers, configured from the environment (names match .env.example)."""
import os
from functools import lru_cache
from urllib.parse import urlparse

from minio import Minio

# fixed region: clients sign requests offline, without asking MinIO for the bucket location
REGION = "us-east-1"


@lru_cache
def client(endpoint: str, access_key: str, secret_key: str) -> Minio:
    url = urlparse(endpoint)
    return Minio(url.netloc, access_key=access_key, secret_key=secret_key,
                 secure=url.scheme == "https", region=REGION)


def client_from_env() -> Minio:
    return client(os.environ.get("MINIO_ENDPOINT", "http://localhost:9000"),
                  os.environ.get("MINIO_ROOT_USER", "tourmind"),
                  os.environ.get("MINIO_ROOT_PASSWORD", "tourmind-secret"))
