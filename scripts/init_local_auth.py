"""Create a random local signing key once; never rotate or disclose existing bytes."""

import os
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def initialize(directory: Path) -> None:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt" and directory.stat().st_mode & 0o077:
        raise ValueError("Session key directory must be private")
    path = directory / "access-key"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    except FileExistsError:
        with path.open("r", encoding="ascii") as stream:
            raw = stream.read(67)
        if len(raw) > 66:
            raise ValueError("Existing session key is invalid; not replaced")
        value = raw.strip()
        if re.fullmatch(r"[0-9a-f]{64}", value) is None:
            raise ValueError("Existing session key is invalid; not replaced")
    else:
        with os.fdopen(descriptor, "w", encoding="ascii", newline="\n") as stream:
            stream.write(secrets.token_hex(32) + "\n")


if __name__ == "__main__":
    try:
        initialize(ROOT / ".local/auth")
    except OSError, ValueError:
        raise SystemExit("Session key setup failed; existing files were not replaced") from None
    print("Local session signing key ready; existing values unchanged.")
