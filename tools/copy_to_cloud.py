"""Copy the published data from the local SQLite database to the class MySQL database (cloud bonus).

    .venv/Scripts/python tools/copy_to_cloud.py

Reads data/benchmarks.db (read only) and replaces the six tables in our own database (DB_NAME in .env) in one
transaction. Safe to run again. `benchtrack.pipeline publish` does the same automatically after each approved run.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from benchtrack.cloud import copy_from_sqlite  # noqa: E402
from benchtrack.config import DB_PATH  # noqa: E402

if not DB_PATH.exists():
    raise SystemExit(f"{DB_PATH} does not exist: publish a run first.")
counts = copy_from_sqlite(DB_PATH)
ok = all(a == b for a, b in counts.values())
for t, (local, cloud) in counts.items():
    print(f"{t:<13} local {local:>4}   cloud {cloud:>4}   {'OK' if local == cloud else 'MISMATCH'}")
print("All tables match." if ok else "Row counts differ: check the output above.")
sys.exit(0 if ok else 1)
