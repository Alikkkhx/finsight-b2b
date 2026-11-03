"""Generate local development passwords once, without printing or replacing them."""

import os
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
directory = root / ".local/db"
directory.mkdir(mode=0o700, parents=True, exist_ok=True)
if os.name != "nt" and directory.stat().st_mode & 0o077:
    raise SystemExit("Database secret directory must be private (0700)")
for name in ("postgres-password", "migrator-password", "runtime-password"):
    path = directory / name
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    except FileExistsError:
        if not path.is_file() or len(path.read_text(encoding="utf-8").strip()) < 32:
            raise SystemExit(f"Invalid existing password file: {name}; not overwritten.") from None
        # Private directory protects host traversal; each read-only file is mounted separately.
        path.chmod(0o444)
    else:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(secrets.token_urlsafe(32) + "\n")
print("Local database password files are ready; no existing credentials were changed.")
