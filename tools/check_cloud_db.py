"""Check the login to the class MySQL database: runs SELECT USER(), DATABASE() and lists our tables. Read only.

    .venv/Scripts/python tools/check_cloud_db.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlalchemy import text  # noqa: E402

from benchtrack.cloud import engine, read_env  # noqa: E402

eng = engine(read_env())
try:
    with eng.connect() as con:
        user, db = con.execute(text("SELECT USER(), DATABASE()")).one()
        print(f"Connected as {user}, database {db}")
        tables = [r[0] for r in con.execute(text("SHOW TABLES"))]
        print("Tables:", ", ".join(tables) if tables else "(none yet)")
finally:
    eng.dispose()  # close the connection: the account allows only 5 at a time
