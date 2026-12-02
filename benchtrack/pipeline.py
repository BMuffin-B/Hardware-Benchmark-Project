"""Workflow command line.

  python -m benchtrack.pipeline stage   data/raw/<file>.csv     steps 1-3: check, clean, score (nothing published)
  python -m benchtrack.pipeline verify  work/runs/<run_id>      step 4a: independent recalculation check
  python -m benchtrack.pipeline publish work/runs/<run_id> --approved-by "<name>"
                                                                step 5: write to the database (needs PASS review + a person)
  python -m benchtrack.pipeline log     work/runs/<run_id> <actor> <step> "<message>"
  python -m benchtrack.pipeline status                          what is in the database now

Exit codes: 0 ok, 2 stopped safely (problem in the data or a missing approval), 1 unexpected error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from . import clean, db, scoring
from .config import DB_PATH, ROOT, RUNS_DIR, load_catalog, load_scoring, load_tests
from .runlog import RunLog

STOPPED = 2

CLEAN_COLS = ["raw_line", "batch_id", "component_id", "test_id", "value", "samples", "test_date",
              "settings", "source", "data_origin", "notes"]
RESULT_COLS = ["component_id", "test_id", "group", "value", "samples", "measurements", "first_date",
               "last_date", "data_origin", "reference_id", "reference_value", "index_uncapped", "index", "set_aside", "sources"]
SCORE_COLS = ["component_id", "category", "gaming_score", "productivity_score", "efficiency_score",
              "overall_score", "partial", "value_index"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(p)


# ---------------------------------------------------------------- stage
def cmd_stage(raw_path: Path) -> int:
    raw_path = raw_path.resolve()
    if not raw_path.exists():
        print(f"STOPPED: raw file not found: {raw_path}")
        return STOPPED
    run_id = f"{datetime.now():%Y%m%d-%H%M%S}_{raw_path.stem}"
    log = RunLog(RUNS_DIR / run_id)
    log.write("start", f"run {run_id} on {rel(raw_path)}")

    catalog, scoring_cfg = load_catalog(), load_scoring()
    tests, derived = load_tests()
    state = db.published_state()
    digest = sha256(raw_path)
    log.write("start", f"raw file sha256 {digest[:16]}...; database has {len(state['runs'])} published run(s)")

    def stop(reason: str, details=None) -> int:
        log.save_json("01_validation.json", {"status": "STOPPED", "reason": reason, "details": details})
        log.write("STOPPED", reason)
        (log.dir / "summary.md").write_text(
            f"# Run {run_id}: STOPPED\n\nRaw file: `{rel(raw_path)}`\n\n**Reason:** {reason}\n\n"
            "Nothing was cleaned, scored or published. The raw file was not changed.\n"
            "A person must look at the file before it is run again.\n", encoding="utf-8")
        return STOPPED

    if digest in state["hashes"]:
        return stop("this exact file has already been published (same sha256); refusing to count it twice")

    # Step 1: file-level checks
    columns, rows = clean.read_raw(raw_path)
    problems = clean.file_checks(columns, rows)
    if problems:
        return stop("file structure problem: " + "; ".join(problems))
    hits = clean.scan_for_instructions(rows)
    if hits:
        lines = ", ".join(str(h["raw_line"]) for h in hits)
        return stop(f"the file contains text that reads like instructions to an agent (raw line(s) {lines}). "
                    "Data is never treated as instructions; a person must inspect this file.", hits)
    log.write("1-check", f"{len(rows)} data rows, all required columns present, no instruction-like text")

    # Step 2: clean each row
    today = date.today()
    accepted, rejected, dups, warnings = clean.clean_rows(rows, catalog, tests, scoring_cfg, today)
    share = len(rejected) / len(rows)
    log.save_csv("02_clean.csv", accepted, CLEAN_COLS)
    log.save_csv("02_rejected.csv", rejected, ["raw_line", "component", "test", "result", "reasons"])
    log.save_json("01_validation.json", {
        "status": "OK", "rows_in": len(rows), "accepted": len(accepted), "rejected": len(rejected),
        "duplicates": dups, "warnings": warnings, "reject_share": round(share, 3)})
    log.write("2-clean", f"accepted {len(accepted)}, rejected {len(rejected)}, exact duplicates dropped {len(dups)}, "
                         f"warnings {len(warnings)}")
    for r in rejected:
        log.write("2-clean", f"rejected raw line {r['raw_line']}: {r['reasons']}")
    max_share = scoring_cfg["validation"]["max_reject_share"]
    if share > max_share or not accepted:
        return stop(f"{share:.0%} of rows were rejected (limit {max_share:.0%}). The file looks broken; "
                    "see 02_rejected.csv")

    # Step 3: score everything (already published measurements + this batch)
    all_ms = state["measurements"] + accepted
    results = scoring.aggregate(all_ms, scoring_cfg["rules"]["origin_priority"])
    scoring.add_derived(results, derived)
    indexed = scoring.index_results(results, {**tests, **derived}, catalog, scoring_cfg)
    scores = scoring.score_components(indexed, catalog, scoring_cfg)
    log.save_csv("03_results.csv", indexed, RESULT_COLS)
    log.save_csv("03_scores.csv", scores, SCORE_COLS)
    for cat, ref in scoring_cfg["reference_parts"].items():
        if not any(r["component_id"] == ref["component_id"] for r in indexed):
            return stop(f"the {cat} reference part {ref['component_id']} has no results, so no {cat} index can be stated")
    log.write("3-score", f"{len(indexed)} component-test results from {len(all_ms)} measurements; "
                         f"{len(scores)} components scored")

    previous = {}
    if DB_PATH.exists():
        with closing(sqlite3.connect(DB_PATH)) as con:
            previous = {r[0]: r[1] for r in con.execute("SELECT component_id, overall_score FROM scores")}
    log.save_json("staged.json", {
        "run_id": run_id, "raw_file": rel(raw_path), "raw_sha256": digest,
        "staged_at": datetime.now().isoformat(timespec="seconds"), "db_runs_at_stage": state["runs"],
        "rows_in": len(rows), "rows_accepted": len(accepted), "rows_rejected": len(rejected),
        "rows_duplicate": len(dups), "accepted": accepted, "indexed": indexed, "scores": scores})
    write_summary(log, run_id, raw_path, rows, accepted, rejected, dups, warnings, scores, previous, catalog)
    log.write("3-score", "STAGED. Next: reviewer check (verify + review.md), then a person approves publishing")
    return 0


def write_summary(log, run_id, raw_path, rows, accepted, rejected, dups, warnings, scores, previous, catalog):
    reasons = Counter(r["reasons"].split(" (")[0].split(";")[0] for r in rejected)
    lines = [f"# Run {run_id}: STAGED (not yet published)", "",
             f"Raw file: `{rel(raw_path)}`", "",
             "| Rows in file | Accepted | Rejected | Exact duplicates dropped | Warnings |",
             "|---|---|---|---|---|",
             f"| {len(rows)} | {len(accepted)} | {len(rejected)} | {len(dups)} | {len(warnings)} |", ""]
    if rejected:
        lines += ["## Rejected rows", "", "| Raw line | Component | Test | Result | Reason |", "|---|---|---|---|---|"]
        lines += [f"| {r['raw_line']} | {r['component']} | {r['test']} | {r['result']} | {r['reasons']} |" for r in rejected]
        lines.append("")
    lines += ["## Overall score after this run (default weights)", "",
              "| Part | Category | Before | After | Change | Value index |", "|---|---|---|---|---|---|"]
    for s in sorted(scores, key=lambda s: (s["category"], -(s["overall_score"] or 0))):
        before = previous.get(s["component_id"])
        after = s["overall_score"]
        change = f"{after - before:+.1f}" if before is not None and after is not None else "new"
        val = f"{s['value_index']:.0f}" if s["value_index"] else "-"
        name = catalog[s["component_id"]]["name"] + (" (partial)" if s["partial"] else "")
        if catalog[s["component_id"]]["status"] == "upcoming":
            name += " [projected]"
        before_txt = f"{before:.1f}" if before is not None else "-"
        lines.append(f"| {name} | {s['category']} | {before_txt} | {after:.1f} | {change} | {val} |")
    (log.dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- publish
def read_verdict(run_dir: Path) -> str | None:
    review = run_dir / "review.md"
    if not review.exists():
        return None
    for line in review.read_text(encoding="utf-8").splitlines():
        if line.strip().upper().startswith("VERDICT:"):
            return line.split(":", 1)[1].strip().upper()
    return None


def cmd_publish(run_dir: Path, approved_by: str) -> int:
    run_dir = run_dir.resolve()
    log = RunLog(run_dir)
    staged_file = run_dir / "staged.json"
    if not staged_file.exists():
        log.write("5-publish", "STOPPED: no staged.json; this run was not staged successfully")
        return STOPPED
    if not approved_by.strip():
        log.write("5-publish", "STOPPED: no person named as approver")
        return STOPPED
    verdict = read_verdict(run_dir)
    if verdict != "PASS":
        log.write("5-publish", f"STOPPED: reviewer verdict is {verdict or 'missing'}; publishing needs VERDICT: PASS in review.md")
        return STOPPED
    vfile = run_dir / "04_verify.json"
    if not vfile.exists() or not json.loads(vfile.read_text(encoding="utf-8"))["passed"]:
        log.write("5-publish", "STOPPED: the verify script has not passed for this run")
        return STOPPED
    staged = json.loads(staged_file.read_text(encoding="utf-8"))
    state = db.published_state()
    if state["runs"] != staged["db_runs_at_stage"]:
        log.write("5-publish", "STOPPED: the database changed after this run was staged; stage the file again")
        return STOPPED
    if staged["raw_sha256"] in state["hashes"]:
        log.write("5-publish", "STOPPED: this raw file is already published")
        return STOPPED

    catalog = load_catalog()
    tests, derived = load_tests()
    run = {k: staged[k] for k in ["run_id", "raw_file", "raw_sha256", "staged_at", "rows_in",
                                  "rows_accepted", "rows_rejected", "rows_duplicate"]}
    run.update(published_at=datetime.now().isoformat(timespec="seconds"), reviewer_verdict=verdict,
               approved_by=approved_by.strip())
    db.publish(run, catalog, tests, derived, staged["accepted"], staged["indexed"], staged["scores"])
    log.save_json("05_publish.json", {**run, "database": rel(DB_PATH)})
    log.write("5-publish", f"PUBLISHED to {rel(DB_PATH)}: {run['rows_accepted']} measurements, "
                           f"{len(staged['scores'])} scores; approved by {run['approved_by']}")
    return copy_to_cloud(log)


def copy_to_cloud(log: RunLog) -> int:
    """After an approved publish, mirror the local database to the class MySQL database (cloud bonus).

    Skipped when .env has no login, or when BENCHTRACK_DB points at a test database.
    """
    from . import cloud
    if os.environ.get("BENCHTRACK_DB"):
        log.write("5-publish", "cloud copy skipped: BENCHTRACK_DB is set (test database)")
        return 0
    if not cloud.configured():
        log.write("5-publish", "cloud copy skipped: no class database login in .env")
        return 0
    try:
        counts = cloud.copy_from_sqlite(DB_PATH)
    except Exception as e:  # the local publish stands; the copy can be repeated with tools/copy_to_cloud.py
        log.write("5-publish", f"CLOUD COPY FAILED ({type(e).__name__}); local database is published. "
                               "Run tools/copy_to_cloud.py to retry")
        return 1
    bad = {t: c for t, c in counts.items() if c[0] != c[1]}
    if bad:
        log.write("5-publish", f"CLOUD COPY MISMATCH: {bad}. Run tools/copy_to_cloud.py to retry")
        return 1
    log.write("5-publish", "copied to the class database: " + ", ".join(f"{t} {c[1]}" for t, c in counts.items()))
    return 0


# ---------------------------------------------------------------- status
def cmd_status() -> int:
    if not DB_PATH.exists():
        print("No database yet. Stage and publish a raw file first.")
        return 0
    with closing(db.connect()) as con:
        for r in con.execute("SELECT run_id, raw_file, published_at, rows_accepted, approved_by FROM runs ORDER BY published_at"):
            print(dict(r))
        n = con.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
        print(f"{n} measurements, latest test date:",
              con.execute("SELECT MAX(test_date) FROM measurements").fetchone()[0])
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="benchtrack.pipeline", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stage"); s.add_argument("raw_file", type=Path)
    v = sub.add_parser("verify"); v.add_argument("run_dir", type=Path)
    pb = sub.add_parser("publish"); pb.add_argument("run_dir", type=Path); pb.add_argument("--approved-by", required=True)
    lg = sub.add_parser("log"); lg.add_argument("run_dir", type=Path); lg.add_argument("actor"); lg.add_argument("step"); lg.add_argument("message")
    sub.add_parser("status")
    a = p.parse_args(argv)
    if a.cmd == "stage":
        return cmd_stage(a.raw_file)
    if a.cmd == "verify":
        from .verify import run_verify
        return run_verify(a.run_dir.resolve())
    if a.cmd == "publish":
        return cmd_publish(a.run_dir, a.approved_by)
    if a.cmd == "log":
        RunLog(a.run_dir.resolve()).write(a.step, a.message, actor=a.actor)
        return 0
    return cmd_status()


if __name__ == "__main__":
    sys.exit(main())
