"""Safe local storage diagnostics; no object keys, credentials or raw errors in logs."""

import argparse
import io
import json
import logging

from app.core.config import ConfigurationError
from app.core.logging import configure_logging, event
from app.storage.adapter import ObjectKey, S3ObjectStore, StorageCode, StorageError


def probe(store: S3ObjectStore) -> None:
    key = ObjectKey.probe()
    payload = "metric,value\nтехническая_проверка,1\n".encode()
    try:
        uploaded = store.put(key, io.BytesIO(payload), content_type="text/csv")
        if store.head(key) != uploaded:
            raise StorageError(StorageCode.INTEGRITY)
        output = io.BytesIO()
        if store.get(key, output) != uploaded or output.getvalue() != payload:
            raise StorageError(StorageCode.INTEGRITY)
    finally:
        store.delete(key)
    try:
        store.head(key)
    except StorageError as error:
        if error.code == StorageCode.NOT_FOUND:
            return
        raise
    raise StorageError(StorageCode.INTEGRITY)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("check", "probe"))
    args = parser.parse_args()
    configure_logging("INFO")
    try:
        with S3ObjectStore() as store:
            if args.command == "check":
                store.check()
            else:
                probe(store)
        event("storage_checked")
        print(json.dumps({"status": "reachable" if args.command == "check" else "completed"}))
    except ConfigurationError:
        event("storage_failed", level=logging.ERROR, code="CONFIGURATION_INVALID")
        print(json.dumps({"status": "failed", "code": "CONFIGURATION_INVALID"}))
        raise SystemExit(2) from None
    except Exception as error:
        code = error.code.value if isinstance(error, StorageError) else "STORAGE_UNAVAILABLE"
        event("storage_failed", level=logging.ERROR, code=code)
        print(json.dumps({"status": "failed", "code": code}))
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
