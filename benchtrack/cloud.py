"""Connection to the class MySQL database (cloud bonus).

The login lives only in `.env` (workflow scripts) or `.streamlit/secrets.toml` / the host's secrets (dashboard).
Neither file is committed. Nothing here prints the password.
"""
from __future__ import annotations

import os
import ssl
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEYS = ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME")


def read_env(path: Path = ROOT / ".env") -> dict:
    """The five DB_ values from .env (or the environment). Missing or empty values raise a clear error."""
    vals = {k: os.environ.get(k, "") for k in KEYS}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() in KEYS and v.strip():
                    vals[k.strip()] = v.strip().strip('"').strip("'")
    missing = [k for k in KEYS if not vals[k]]
    if missing:
        raise SystemExit(f"Fill in {', '.join(missing)} in {path.name} first (see the instructor's email).")
    return vals


def _ssl_context() -> ssl.SSLContext:
    # The class server requires an encrypted connection. Its certificate is signed by the host's own CA,
    # which is not in the public trust store, so the traffic is encrypted but the certificate is not verified.
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def configured(path: Path = ROOT / ".env") -> bool:
    """True when .env has all five DB_ values."""
    try:
        read_env(path)
        return True
    except SystemExit:
        return False


# Same tables and columns as the SQLite schema in benchtrack/db.py, in MySQL types.
TABLES = {
    "components": """component_id VARCHAR(64) PRIMARY KEY, name VARCHAR(128) NOT NULL, vendor VARCHAR(32),
        category VARCHAR(16), family VARCHAR(128), status VARCHAR(16), release_date VARCHAR(10), msrp_usd DOUBLE,
        price_basis TEXT, cores INT, threads INT, boost_clock_ghz DOUBLE, memory_gb DOUBLE, memory_type VARCHAR(32),
        power_w DOUBLE, process_node VARCHAR(32), spec_confidence VARCHAR(32), spec_source TEXT""",
    "tests": """test_id VARCHAR(64) PRIMARY KEY, category VARCHAR(16), label VARCHAR(128), test_group VARCHAR(32),
        unit VARCHAR(64), higher_is_better INT, about TEXT, source_kind TEXT, derived INT""",
    "runs": """run_id VARCHAR(128) PRIMARY KEY, raw_file VARCHAR(255), raw_sha256 CHAR(64) UNIQUE,
        staged_at VARCHAR(32), published_at VARCHAR(32), rows_in INT, rows_accepted INT, rows_rejected INT,
        rows_duplicate INT, reviewer_verdict VARCHAR(16), approved_by VARCHAR(64)""",
    "measurements": """run_id VARCHAR(128), raw_line INT, batch_id VARCHAR(128), component_id VARCHAR(64),
        test_id VARCHAR(64), value DOUBLE, samples INT, test_date VARCHAR(10), settings TEXT, source TEXT,
        data_origin VARCHAR(32), notes TEXT, PRIMARY KEY (run_id, raw_line)""",
    "results": """component_id VARCHAR(64), test_id VARCHAR(64), value DOUBLE, samples INT, measurements INT,
        first_date VARCHAR(10), last_date VARCHAR(10), data_origin VARCHAR(32), sources TEXT, set_aside INT,
        test_group VARCHAR(32), reference_id VARCHAR(64), reference_value DOUBLE, idx_uncapped DOUBLE, idx DOUBLE,
        run_id VARCHAR(128), PRIMARY KEY (component_id, test_id)""",
    "scores": """component_id VARCHAR(64) PRIMARY KEY, category VARCHAR(16), gaming_score DOUBLE,
        productivity_score DOUBLE, efficiency_score DOUBLE, overall_score DOUBLE, partial INT, value_index DOUBLE,
        run_id VARCHAR(128)""",
}
# The public app shows the runs table; the approver's name stays only in the local database and run logs.
APPROVER_LABEL = "Team Member"


def copy_from_sqlite(sqlite_path: Path, vals: dict | None = None) -> dict:
    """Make the class database hold exactly what the local SQLite database holds (published data only).

    Creates the six tables if needed, then replaces their rows in one transaction: all or nothing.
    Writes only to our own database (DB_NAME). Returns {table: (local rows, cloud rows)}.
    """
    import sqlite3
    from contextlib import closing

    from sqlalchemy import text

    vals = vals or read_env()
    with closing(sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)) as src:
        src.row_factory = sqlite3.Row
        data = {t: [dict(r) for r in src.execute(f"SELECT * FROM {t}")] for t in TABLES}
    for r in data["runs"]:
        r["approved_by"] = APPROVER_LABEL

    eng = engine(vals)
    try:
        with eng.connect() as con:  # DDL commits on its own in MySQL, so tables are created first
            for t, cols in TABLES.items():
                con.execute(text(f"CREATE TABLE IF NOT EXISTS `{t}` ({cols})"))
            con.commit()
        with eng.begin() as con:  # one transaction for all the rows
            for t, rows in data.items():
                con.execute(text(f"DELETE FROM `{t}`"))
                if rows:
                    cols = list(rows[0])
                    con.execute(text(f"INSERT INTO `{t}` ({', '.join(f'`{c}`' for c in cols)}) "
                                     f"VALUES ({', '.join(':' + c for c in cols)})"), rows)
        with eng.connect() as con:
            return {t: (len(rows), con.execute(text(f"SELECT COUNT(*) FROM `{t}`")).scalar())
                    for t, rows in data.items()}
    finally:
        eng.dispose()  # the account allows only 5 connections at a time


def engine(vals: dict):
    """A SQLAlchemy engine for the class database. Small pool: the account allows 5 connections."""
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL

    url = URL.create("mysql+pymysql", username=vals["DB_USER"], password=vals["DB_PASSWORD"],
                     host=vals["DB_HOST"], port=int(vals["DB_PORT"]), database=vals["DB_NAME"])
    return create_engine(url, connect_args={"ssl": _ssl_context(), "connect_timeout": 15},
                         pool_size=1, max_overflow=1, pool_recycle=280, pool_pre_ping=True)
