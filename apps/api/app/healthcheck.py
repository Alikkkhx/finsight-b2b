"""Container health via the actual local HTTP readiness contract."""

import json
from urllib.request import ProxyHandler, build_opener

from app.core.config import load_settings


def main():
    try:
        settings = load_settings()
        opener = build_opener(ProxyHandler({}))
        with opener.open(
            f"http://127.0.0.1:{settings.api_port}/health/ready", timeout=8
        ) as response:
            body = json.load(response)
            if body != {
                "status": "ready",
                "checks": {"postgresql": "up", "redis": "up", "s3": "up"},
            }:
                raise ValueError
    except Exception:
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
