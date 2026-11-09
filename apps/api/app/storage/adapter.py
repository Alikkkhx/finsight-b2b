"""Bounded S3 operations with SHA-256 verification and server-owned object keys."""

import base64
import hashlib
import re
import shutil
import tempfile
from dataclasses import dataclass
from enum import StrEnum
from time import monotonic
from typing import BinaryIO
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.storage.config import StorageSettings, credentials, storage_settings

CHUNK = 64 * 1024
CONTENT_TYPES = frozenset(
    (
        "application/octet-stream",
        "text/csv",
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
)


class StorageCode(StrEnum):
    UNAVAILABLE = "STORAGE_UNAVAILABLE"
    ACCESS_DENIED = "STORAGE_ACCESS_DENIED"
    NOT_FOUND = "OBJECT_NOT_FOUND"
    TOO_LARGE = "OBJECT_TOO_LARGE"
    TIMEOUT = "OBJECT_READ_TIMEOUT"
    INTEGRITY = "OBJECT_INTEGRITY_FAILED"
    INVALID_KEY = "INVALID_OBJECT_KEY"
    INVALID_CONTENT_TYPE = "INVALID_CONTENT_TYPE"
    EXISTS = "OBJECT_ALREADY_EXISTS"
    ENDPOINT = "STORAGE_ENDPOINT_REJECTED"


class StorageError(RuntimeError):
    def __init__(self, code: StorageCode):
        self.code = code
        super().__init__(code.value)


def _check_read_deadline(deadline: float | None) -> None:
    if deadline is not None and monotonic() >= deadline:
        raise StorageError(StorageCode.TIMEOUT)


@dataclass(frozen=True)
class ObjectKey:
    value: str

    def __post_init__(self):
        parts = self.value.split("/") if isinstance(self.value, str) else []
        if len(parts) == 3 and parts[:2] == ["system", "probes"]:
            identifiers = parts[2:]
        elif len(parts) == 4 and parts[0] == "organizations" and parts[2] == "objects":
            identifiers = [parts[1], parts[3]]
        else:
            raise StorageError(StorageCode.INVALID_KEY)
        try:
            if any(str(UUID(value)) != value for value in identifiers):
                raise ValueError
        except ValueError, TypeError, AttributeError:
            raise StorageError(StorageCode.INVALID_KEY) from None

    @classmethod
    def for_organization(cls, organization_id: UUID) -> ObjectKey:
        if not isinstance(organization_id, UUID):
            raise StorageError(StorageCode.INVALID_KEY)
        return cls(f"organizations/{organization_id}/objects/{uuid4()}")

    @classmethod
    def probe(cls) -> ObjectKey:
        return cls(f"system/probes/{uuid4()}")


@dataclass(frozen=True)
class ObjectInfo:
    size: int
    sha256: str
    content_type: str


def translated(error: ClientError) -> StorageError:
    response = error.response
    status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    code = response.get("Error", {}).get("Code")
    if status == 403 or code in ("AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch"):
        return StorageError(StorageCode.ACCESS_DENIED)
    if status == 404 or code in ("NoSuchKey", "NoSuchBucket", "NotFound"):
        return StorageError(StorageCode.NOT_FOUND)
    if status == 412 or code == "PreconditionFailed":
        return StorageError(StorageCode.EXISTS)
    return StorageError(StorageCode.UNAVAILABLE)


class S3ObjectStore:
    def __init__(self, settings: StorageSettings | None = None):
        self.settings = settings if settings is not None else storage_settings()
        secret = credentials(self.settings)
        # Explicit credentials avoid environment/EC2 credential discovery.
        session = boto3.Session(
            aws_access_key_id=secret.access_key,
            aws_secret_access_key=secret.secret_key,
            region_name="us-east-1",
        )
        self._client = session.client(
            "s3",
            endpoint_url=self.settings.s3_endpoint,
            config=Config(
                signature_version="s3v4",
                connect_timeout=2,
                read_timeout=3,
                retries={"total_max_attempts": 1, "mode": "standard"},
                proxies={},
                s3={"addressing_style": "path"},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )
        self._client.meta.events.register("before-send.s3", self._guard_endpoint)

    def _guard_endpoint(self, request, **kwargs):
        expected = urlsplit(self.settings.s3_endpoint)
        actual = urlsplit(request.url)
        if (actual.scheme, actual.netloc) != (expected.scheme, expected.netloc):
            raise StorageError(StorageCode.ENDPOINT)

    def close(self):
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _call(self, operation: str, key: ObjectKey | None = None, **kwargs):
        if key is not None:
            if not isinstance(key, ObjectKey):
                raise StorageError(StorageCode.INVALID_KEY)
            kwargs["Key"] = key.value
        try:
            return getattr(self._client, operation)(Bucket=self.settings.s3_bucket, **kwargs)
        except ClientError as error:
            raise translated(error) from None
        except BotoCoreError, OSError:
            raise StorageError(StorageCode.UNAVAILABLE) from None

    def check(self) -> None:
        self._call("head_bucket")

    def _info(self, response: dict) -> ObjectInfo:
        size = response.get("ContentLength")
        digest = response.get("Metadata", {}).get("sha256", "")
        content_type = response.get("ContentType", "")
        if not isinstance(size, int) or size < 0 or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise StorageError(StorageCode.INTEGRITY)
        if size > self.settings.s3_max_object_bytes:
            raise StorageError(StorageCode.TOO_LARGE)
        if content_type not in CONTENT_TYPES:
            raise StorageError(StorageCode.INTEGRITY)
        return ObjectInfo(size, digest, content_type)

    def head(self, key: ObjectKey) -> ObjectInfo:
        return self._info(self._call("head_object", key))

    def delete(self, key: ObjectKey) -> None:
        # S3 deletion is idempotent, including an already missing object.
        self._call("delete_object", key)

    def put(
        self, key: ObjectKey, source: BinaryIO, *, content_type: str = "application/octet-stream"
    ) -> ObjectInfo:
        if not isinstance(key, ObjectKey):
            raise StorageError(StorageCode.INVALID_KEY)
        if content_type not in CONTENT_TYPES:
            raise StorageError(StorageCode.INVALID_CONTENT_TYPE)
        digest = hashlib.sha256()
        md5 = hashlib.md5(usedforsecurity=False)  # S3 transport checksum, not password hashing.
        size = 0
        with tempfile.TemporaryFile() as staged:
            while chunk := source.read(CHUNK):
                size += len(chunk)
                if size > self.settings.s3_max_object_bytes:
                    raise StorageError(StorageCode.TOO_LARGE)
                digest.update(chunk)
                md5.update(chunk)
                staged.write(chunk)
            staged.seek(0)
            self._call(
                "put_object",
                key,
                Body=staged,
                ContentLength=size,
                ContentMD5=base64.b64encode(md5.digest()).decode("ascii"),
                ContentType=content_type,
                Metadata={"sha256": digest.hexdigest()},
                IfNoneMatch="*",
            )
        return ObjectInfo(size, digest.hexdigest(), content_type)

    def get(
        self, key: ObjectKey, destination: BinaryIO, *, deadline: float | None = None
    ) -> ObjectInfo:
        _check_read_deadline(deadline)
        response = self._call("get_object", key)
        body = response["Body"]
        try:
            info = self._info(response)
            digest = hashlib.sha256()
            size = 0
            with tempfile.TemporaryFile() as staged:
                while chunk := body.read(CHUNK):
                    _check_read_deadline(deadline)
                    size += len(chunk)
                    if size > self.settings.s3_max_object_bytes:
                        raise StorageError(StorageCode.TOO_LARGE)
                    digest.update(chunk)
                    staged.write(chunk)
                _check_read_deadline(deadline)
                if size != info.size or digest.hexdigest() != info.sha256:
                    raise StorageError(StorageCode.INTEGRITY)
                staged.seek(0)
                shutil.copyfileobj(staged, destination, CHUNK)
            return info
        except BotoCoreError, OSError:
            raise StorageError(StorageCode.UNAVAILABLE) from None
        finally:
            body.close()
