"""Creates the MinIO buckets from 02 §4 and makes sure they are private (DAT-03).

Runs once at `docker compose up`, after MinIO is healthy. Idempotent.
"""
import os
import sys
import time
from urllib.parse import urlparse

from minio import Minio
from minio.error import S3Error

BUCKETS = ["raw", "derived", "reference", "documents", "renders", "assets"]


def client() -> Minio:
    endpoint = urlparse(os.environ.get("MINIO_ENDPOINT", "http://minio:9000"))
    return Minio(
        endpoint.netloc,
        access_key=os.environ["MINIO_ROOT_USER"],
        secret_key=os.environ["MINIO_ROOT_PASSWORD"],
        secure=endpoint.scheme == "https",
    )


def main() -> int:
    mc = client()
    for attempt in range(30):
        try:
            mc.list_buckets()
            break
        except Exception as exc:  # MinIO still starting
            if attempt == 29:
                print(f"minio not reachable: {exc}", file=sys.stderr)
                return 1
            time.sleep(1)

    for name in BUCKETS:
        if not mc.bucket_exists(name):
            mc.make_bucket(name)
            print(f"created bucket {name}")
        # private: no bucket policy means no anonymous access
        try:
            mc.delete_bucket_policy(name)
        except S3Error as exc:
            if exc.code != "NoSuchBucketPolicy":
                raise
    print(f"buckets ready: {', '.join(BUCKETS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
