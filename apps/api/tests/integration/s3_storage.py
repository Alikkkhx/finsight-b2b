"""Explicit Linux live S3 suite: an actual owned SeaweedFS node is mandatory."""

import hashlib
import io
import socket
from contextlib import closing
from uuid import uuid4

import boto3
import pytest
from app.storage.__main__ import probe
from app.storage.adapter import ObjectKey, S3ObjectStore, StorageCode, StorageError
from app.storage.config import credentials
from botocore import UNSIGNED
from botocore.config import Config
from botocore.exceptions import ClientError


@pytest.fixture
def store():
    try:
        value = S3ObjectStore()
        value.check()
    except Exception:
        pytest.fail("Private S3 unavailable; initialize/start the owned dev storage", pytrace=False)
    with value:
        yield value


def test_real_probe(store):
    probe(store)


@pytest.mark.parametrize("size", [0, 25 * 1024 * 1024])
def test_empty_and_maximum_size_roundtrip(store, size):
    key = ObjectKey.probe()
    payload = b"x" * size
    try:
        info = store.put(key, io.BytesIO(payload))
        assert info.size == size
        output = io.BytesIO()
        assert store.get(key, output) == info
        assert output.getvalue() == payload
    finally:
        store.delete(key)


def test_incorrect_transport_checksum_is_rejected(store):
    key = ObjectKey.probe()
    try:
        with pytest.raises(ClientError) as failure:
            store._client.put_object(
                Bucket=store.settings.s3_bucket,
                Key=key.value,
                Body=b"technical-checksum-test",
                ContentMD5="AAAAAAAAAAAAAAAAAAAAAA==",
            )
        assert failure.value.response["ResponseMetadata"]["HTTPStatusCode"] == 400
        assert failure.value.response["Error"]["Code"] == "BadDigest"
        with pytest.raises(StorageError) as missing:
            store.head(key)
        assert missing.value.code == StorageCode.NOT_FOUND
    finally:
        store.delete(key)


def test_streamed_roundtrip_and_conditional_write(store):
    key = ObjectKey.for_organization(uuid4())
    payload = "технический CSV\n".encode() + b"x" * (2 * 1024 * 1024 + 17)
    try:
        created = store.put(key, io.BytesIO(payload), content_type="text/csv")
        assert created.size == len(payload)
        assert created.sha256 == hashlib.sha256(payload).hexdigest()
        assert store.head(key) == created
        with pytest.raises(StorageError) as failure:
            store.put(key, io.BytesIO(b"replacement"))
        assert failure.value.code == StorageCode.EXISTS
        output = io.BytesIO()
        assert store.get(key, output) == created
        assert output.getvalue() == payload
    finally:
        store.delete(key)
    store.delete(key)  # The supported S3 delete contract is idempotent.
    with pytest.raises(StorageError) as failure:
        store.head(key)
    assert failure.value.code == StorageCode.NOT_FOUND


@pytest.mark.parametrize(
    "operation", ["get_object", "head_object", "list_objects_v2", "put_object", "delete_object"]
)
def test_anonymous_requests_are_denied(store, operation):
    key = ObjectKey.probe()
    try:
        store.put(key, io.BytesIO(b"private technical object"))
        with closing(
            boto3.client(
                "s3",
                endpoint_url=store.settings.s3_endpoint,
                aws_access_key_id="unused",
                aws_secret_access_key="unused",
                region_name="us-east-1",
                config=Config(
                    signature_version=UNSIGNED,
                    connect_timeout=2,
                    read_timeout=3,
                    retries={"total_max_attempts": 1},
                    proxies={},
                    s3={"addressing_style": "path"},
                ),
            )
        ) as anonymous:
            args = {"Bucket": store.settings.s3_bucket}
            if operation != "list_objects_v2":
                args["Key"] = key.value
            if operation == "put_object":
                args["Body"] = b"unauthorized-write"
            with pytest.raises(ClientError) as failure:
                getattr(anonymous, operation)(**args)
            assert failure.value.response["ResponseMetadata"]["HTTPStatusCode"] == 403
    finally:
        store.delete(key)


def test_wrong_secret_and_bucket_admin_are_denied(store):
    secret = credentials(store.settings)
    with closing(
        boto3.client(
            "s3",
            endpoint_url=store.settings.s3_endpoint,
            aws_access_key_id=secret.access_key,
            aws_secret_access_key="wrong-test-secret",
            region_name="us-east-1",
            config=Config(
                connect_timeout=2, read_timeout=3, retries={"total_max_attempts": 1}, proxies={}
            ),
        )
    ) as wrong:
        with pytest.raises(ClientError) as failure:
            wrong.head_bucket(Bucket=store.settings.s3_bucket)
        assert failure.value.response["ResponseMetadata"]["HTTPStatusCode"] == 403
    for operation, bucket in (
        # GetBucketPolicy is a Read operation in SeaweedFS. Delete requires Admin;
        # the owned dev bucket has no policy, and no data object is touched by this check.
        ("delete_bucket_policy", store.settings.s3_bucket),
        ("list_objects_v2", "unrelated-bucket"),
    ):
        with pytest.raises(ClientError) as failure:
            getattr(store._client, operation)(Bucket=bucket)
        assert failure.value.response["ResponseMetadata"]["HTTPStatusCode"] == 403


def test_corrupt_object_is_not_returned(store):
    key = ObjectKey.probe()
    try:
        store._client.put_object(
            Bucket=store.settings.s3_bucket,
            Key=key.value,
            Body=b"corrupted-data",
            Metadata={"sha256": "0" * 64},
            ContentType="application/octet-stream",
        )
        output = io.BytesIO()
        with pytest.raises(StorageError) as failure:
            store.get(key, output)
        assert failure.value.code == StorageCode.INTEGRITY
        assert output.getvalue() == b""
    finally:
        store.delete(key)


def test_object_limit_rejects_before_upload(store, monkeypatch):
    key = ObjectKey.probe()
    monkeypatch.setenv("FINSIGHT_S3_MAX_OBJECT_BYTES", "128")
    try:
        with S3ObjectStore() as limited:
            with pytest.raises(StorageError) as failure:
                limited.put(key, io.BytesIO(b"x" * 129))
            assert failure.value.code == StorageCode.TOO_LARGE
        with pytest.raises(StorageError) as failure:
            store.head(key)
        assert failure.value.code == StorageCode.NOT_FOUND
    finally:
        store.delete(key)


def test_only_s3_port_is_reachable_from_client_network(store):
    with socket.create_connection(("seaweedfs", 8333), timeout=1):
        pass
    for port in (
        8334,
        18334,
        8888,
        18888,
        9333,
        19333,
        9340,
        19340,
        12535,
        22535,
        23646,
        33646,
        7333,
        6060,
        8181,
        9101,
        18333,
    ):
        with pytest.raises(OSError):
            with socket.create_connection(("seaweedfs", port), timeout=0.5):
                pytest.fail("Non-S3 storage port exposed to client network", pytrace=False)
