"""Run the pinned actionlint binary after verifying the upstream archive SHA-256."""

import hashlib
import io
import os
import platform
import subprocess
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.7.12"
ARCHIVES = {
    "Windows": (
        "windows_amd64.zip",
        "6e7241b51e6817ea6a047693d8e6fed13b31819c9a0dd6c5a726e1592d22f6e9",
        384924919,
    ),
    "Linux": (
        "linux_amd64.tar.gz",
        "8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8",
        384924896,
    ),
}


def main():
    system = platform.system()
    if system not in ARCHIVES or platform.machine().lower() not in ("amd64", "x86_64"):
        raise SystemExit("The checked actionlint toolchain supports Windows/Linux amd64")
    suffix, digest, asset_id = ARCHIVES[system]
    directory = ROOT / ".local/tools/actionlint" / VERSION
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory / suffix
    if not archive.exists():
        # The pinned release asset API also works when the download route returns 504.
        url = f"https://api.github.com/repos/rhysd/actionlint/releases/assets/{asset_id}"
        request = urllib.request.Request(url, headers={"Accept": "application/octet-stream"})
        with urllib.request.urlopen(request, timeout=60) as response:
            data = response.read(32 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit("actionlint archive checksum mismatch")
        archive.write_bytes(data)
    data = archive.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("Cached actionlint archive checksum mismatch")
    name = "actionlint.exe" if os.name == "nt" else "actionlint"
    if system == "Windows":
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            binary = package.read(name)
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as package:
            binary = package.extractfile(name).read()
    executable = directory / name
    executable.write_bytes(binary)
    executable.chmod(0o755)
    subprocess.run([str(executable), str(ROOT / ".github/workflows/ci.yml")], check=True, cwd=ROOT)


if __name__ == "__main__":
    main()
