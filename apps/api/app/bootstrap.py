"""Explicit operator command; never imported as a FastAPI route or startup seed."""

from app.modules.auth.bootstrap.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
