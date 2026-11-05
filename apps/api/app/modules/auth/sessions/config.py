"""Explicit file-backed signing key, loaded only by the session service caller."""

import os
import re
from pathlib import Path

from pydantic import SecretBytes

from app.modules.auth.sessions.tokens import TokenCodec

ROOT = Path(__file__).resolve().parents[6]


def load_codec(path: Path | None = None) -> TokenCodec:
    try:
        target = path or Path(
            os.environ.get("FINSIGHT_SESSION_KEY_FILE", ROOT / ".local/auth/access-key")
        )
        with target.open("r", encoding="ascii") as stream:
            raw = stream.read(67)
        if len(raw) > 66:
            raise ValueError("Invalid key file length")
        encoded = raw.strip()
        if re.fullmatch(r"[0-9a-f]{64}", encoded) is None:
            raise ValueError("Invalid key file")
        return TokenCodec(SecretBytes(bytes.fromhex(encoded)))
    except OSError, ValueError, TypeError:
        raise ValueError("Session signing key file is missing or invalid") from None
