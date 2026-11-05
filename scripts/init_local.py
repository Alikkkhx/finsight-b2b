"""Initialize all local secrets, preserving existing values and data volumes."""

import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for script in (
    "init_local_db.py",
    "init_local_queue.py",
    "init_local_storage.py",
    "init_local_auth.py",
):
    runpy.run_path(str(ROOT / "scripts" / script), run_name="__main__")
