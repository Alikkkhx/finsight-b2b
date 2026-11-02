"""Prepare private dev Redis credentials/ACL once, without rotation or disclosure."""

import hashlib
import os
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def initialize(directory: Path) -> None:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt" and directory.stat().st_mode & 0o077:
        raise ValueError("Queue secret directory must be private (0700)")
    password_file = directory / "queue-password"
    try:
        descriptor = os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    except FileExistsError:
        password = password_file.read_text(encoding="utf-8").strip()
    else:
        password = secrets.token_urlsafe(32)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(password + "\n")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", password):
        raise ValueError("Existing queue password is invalid; not overwritten")
    digest = hashlib.sha256(password.encode()).hexdigest()
    acl = (
        "user default off\n"
        f"user finsight_queue on #{digest} "
        "~finsight_broker:* ~finsight_result:* &finsight_result:* "
        "-@all +@read +@write +@transaction +@connection +@pubsub "
        "-@admin -@dangerous -keys -scan -randomkey -dbsize -info "
        "+client|setname +client|setinfo +eval +evalsha +script|load +script|exists\n"
    )
    acl_file = directory / "users.acl"
    try:
        descriptor = os.open(acl_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    except FileExistsError:
        if acl_file.read_text(encoding="utf-8") != acl:
            raise ValueError("Existing Redis ACL differs; not overwritten or rotated")
    else:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(acl)


if __name__ == "__main__":
    try:
        initialize(ROOT / ".local/queue")
    except OSError, ValueError:
        raise SystemExit(
            "Queue credential setup failed; existing files were not replaced"
        ) from None
    print("Local queue credentials and ACL are ready; no existing credentials were changed.")
