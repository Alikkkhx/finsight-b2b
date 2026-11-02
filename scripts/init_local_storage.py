"""Generate private local S3 credentials/config once; never rotate existing values."""

import json
import os
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def write_once(path: Path, text: str):
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != text:
            raise ValueError("Existing storage config differs; not overwritten") from None
    else:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)


def initialize(directory: Path):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt" and directory.stat().st_mode & 0o077:
        raise ValueError("Storage secret directory must be private (0700)")
    path = directory / "credentials.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = {"access_key": secrets.token_urlsafe(24), "secret_key": secrets.token_urlsafe(32)}
    if not isinstance(data, dict) or set(data) != {"access_key", "secret_key"}:
        raise ValueError("Invalid existing credentials")
    if not all(
        isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{32,128}", value)
        for value in data.values()
    ):
        raise ValueError("Invalid existing credentials")
    write_once(path, json.dumps(data, indent=2) + "\n")
    identity = {
        "identities": [
            {
                "name": "finsight_storage",
                "credentials": [{"accessKey": data["access_key"], "secretKey": data["secret_key"]}],
                "actions": [
                    "Read:finsight-private",
                    "Write:finsight-private",
                    "List:finsight-private",
                ],
            }
        ]
    }
    write_once(directory / "s3.json", json.dumps(identity, indent=2) + "\n")


if __name__ == "__main__":
    try:
        initialize(ROOT / ".local/storage")
    except OSError, ValueError:
        raise SystemExit("Storage setup failed; existing credentials were not replaced") from None
    print("Local storage credentials/config ready; existing values unchanged.")
