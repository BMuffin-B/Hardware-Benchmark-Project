"""SQLite storage. The pipeline is the only writer, and only in the publish step."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS components (
    component_id TEXT PRIMARY KEY, name TEXT NOT NULL, vendor TEXT, category TEXT, family TEXT,
    status TEXT, release_date TEXT, msrp_usd REAL, price_basis TEXT, cores INTEGER, threads INTEGER,
    boost_clock_ghz REAL, memory_gb REAL, memory_type TEXT, power_w REAL, process_node TEXT,
    spec_confidence TEXT, spec_source TEXT
);
CREATE TABLE IF NOT EXISTS tests (
    test_id TEXT PRIMARY KEY, category TEXT, label TEXT, test_group TEXT, unit TEXT,
    higher_is_better INTEGER, about TEXT, source_kind TEXT, derived INTEGER
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, raw_file TEXT, raw_sha256 TEXT UNIQUE, staged_at TEXT, published_at TEXT,
    rows_in INTEGER, rows_accepted INTEGER, rows_rejected INTEGER, rows_duplicate INTEGER,
    reviewer_verdict TEXT, approved_by TEXT
);
CREATE TABLE IF NOT EXISTS measurements (
    run_id TEXT REFERENCES runs(run_id), raw_line INTEGER, batch_id TEXT,
    component_id TEXT REFERENCES components(component_id), test_id TEXT REFERENCES tests(test_id),
    value REAL, samples INTEGER, test_date TEXT, settings TEXT, source TEXT, data_origin TEXT, notes TEXT,
    PRIMARY KEY (run_id, raw_line)
);
CREATE TABLE IF NOT EXISTS results (
    component_id TEXT, test_id TEXT, value REAL, samples INTEGER, measurements INTEGER,
    first_date TEXT, last_date TEXT, data_origin TEXT, sources TEXT, set_aside INTEGER, test_group TEXT,
    reference_id TEXT, reference_value REAL, idx_uncapped REAL, idx REAL, run_id TEXT,
    PRIMARY KEY (component_id, test_id)
);
CREATE TABLE IF NOT EXISTS scores (
    component_id TEXT PRIMARY KEY, category TEXT, gaming_score REAL, productivity_score REAL,
    efficiency_score REAL, overall_score REAL, partial INTEGER, value_index REAL, run_id TEXT
);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def published_state(path: Path = DB_PATH) -> dict:
    """What is already in the database: used to stage against, and to detect changes before publishing."""
    if not path.exists():
        return {"runs": [], "measurements": [], "hashes": set()}
    with closing(connect(path)) as con:
        runs = [r["run_id"] for r in con.execute("SELECT run_id FROM runs ORDER BY published_at")]
        hashes = {r["raw_sha256"] for r in con.execute("SELECT raw_sha256 FROM runs")}
        ms = [dict(r) for r in con.execute("SELECT * FROM measurements")]
    return {"runs": runs, "measurements": ms, "hashes": hashes}


def publish(run: dict, catalog: dict, tests: dict, derived: dict, measurements: list[dict],
            indexed: list[dict], scores: list[dict], path: Path = DB_PATH) -> None:
    """Write one approved run in a single transaction: all or nothing."""
    with closing(connect(path)) as con, con:
        con.executemany(
            "INSERT OR REPLACE INTO components VALUES (:component_id,:name,:vendor,:category,:family,:status,"
            ":release_date,:msrp_usd,:price_basis,:cores,:threads,:boost_clock_ghz,:memory_gb,:memory_type,"
            ":power_w,:process_node,:spec_confidence,:spec_source)",
            [{k: (v if v != "" else None) for k, v in c.items() if k != "aliases"} for c in catalog.values()])
        con.executemany(
            "INSERT OR REPLACE INTO tests VALUES (?,?,?,?,?,?,?,?,?)",
            [(t["test_id"], t["category"], t["label"], t["group"], t["unit"], int(t["higher_is_better"]),
              t.get("about", ""), t.get("source_kind", "derived from other tests"), int(t["test_id"] in derived))
             for t in [*tests.values(), *derived.values()]])
        con.execute(
            "INSERT INTO runs VALUES (:run_id,:raw_file,:raw_sha256,:staged_at,:published_at,:rows_in,"
            ":rows_accepted,:rows_rejected,:rows_duplicate,:reviewer_verdict,:approved_by)", run)
        con.executemany(
            "INSERT INTO measurements VALUES (:run_id,:raw_line,:batch_id,:component_id,:test_id,:value,"
            ":samples,:test_date,:settings,:source,:data_origin,:notes)",
            [{**m, "run_id": run["run_id"]} for m in measurements])
        # results and scores are recalculated from ALL measurements, so replace them wholesale
        con.execute("DELETE FROM results")
        con.executemany(
            "INSERT INTO results VALUES (:component_id,:test_id,:value,:samples,:measurements,:first_date,"
            ":last_date,:data_origin,:sources,:set_aside,:group,:reference_id,:reference_value,:index_uncapped,:index,:run_id)",
            [{**r, "run_id": run["run_id"]} for r in indexed])
        con.execute("DELETE FROM scores")
        con.executemany(
            "INSERT INTO scores VALUES (:component_id,:category,:gaming_score,:productivity_score,"
            ":efficiency_score,:overall_score,:partial,:value_index,:run_id)",
            [{**s, "partial": int(s["partial"]), "run_id": run["run_id"]} for s in scores])
