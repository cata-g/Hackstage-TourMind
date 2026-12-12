"""TC-DAT-07 · DAT-03: after `docker compose up`, the 6 buckets from 02 §4 exist and are private."""
import io
import urllib.error
import urllib.request
import uuid

import pytest
from minio.error import S3Error

pytestmark = pytest.mark.integration

BUCKETS = ["raw", "derived", "reference", "documents", "renders", "assets"]


def test_tc_dat_07_buckets_exist(minio_client):
    names = {b.name for b in minio_client.list_buckets()}
    assert set(BUCKETS) <= names


@pytest.mark.parametrize("bucket", BUCKETS)
def test_tc_dat_07_buckets_have_no_policy(minio_client, bucket):
    with pytest.raises(S3Error) as exc:
        minio_client.get_bucket_policy(bucket)
    assert exc.value.code == "NoSuchBucketPolicy"


@pytest.mark.parametrize("bucket", BUCKETS)
def test_tc_dat_07_anonymous_access_denied(minio_client, minio_endpoint, bucket):
    key = f"_tc_dat_07/{uuid.uuid4()}.txt"
    minio_client.put_object(bucket, key, io.BytesIO(b"x"), length=1)
    try:
        for url in (f"{minio_endpoint}/{bucket}/{key}", f"{minio_endpoint}/{bucket}"):
            with pytest.raises(urllib.error.HTTPError) as exc:
                urllib.request.urlopen(url, timeout=5)
            assert exc.value.code == 403, url
    finally:
        minio_client.remove_object(bucket, key)
