"""Step 4a: an independent check of a staged run.

Written separately from clean.py and scoring.py on purpose: it re-reads the raw
file and the CSV outputs with the plain csv module and recalculates every
figure its own way. If the two disagree, the run must not be published.
Writes 04_verify.json in the run folder.
"""
from __future__ import annotations

import csv
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from .config import CATALOG, DB_PATH, ROOT, SCORING_FILE, TESTS_FILE
from .runlog import RunLog

TOL = 1e-6


def _csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _f(x):
    return None if x in ("", None) else float(x)


def _close(a, b, rel=TOL):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= rel * max(1.0, abs(a), abs(b))


def run_verify(run_dir: Path) -> int:
    log = RunLog(run_dir)
    staged = json.loads((run_dir / "staged.json").read_text(encoding="utf-8"))
    raw_rows = _csv(ROOT / staged["raw_file"])
    raw_by_line = {i: r for i, r in enumerate(raw_rows, start=2)}
    clean_rows = _csv(run_dir / "02_clean.csv")
    rejected = _csv(run_dir / "02_rejected.csv")
    results = _csv(run_dir / "03_results.csv")
    scores = _csv(run_dir / "03_scores.csv")
    validation = json.loads((run_dir / "01_validation.json").read_text(encoding="utf-8"))
    tests_cfg = json.loads(TESTS_FILE.read_text(encoding="utf-8"))
    tests = {t["test_id"]: t for t in tests_cfg["tests"] + tests_cfg["derived"]}
    scoring = json.loads(SCORING_FILE.read_text(encoding="utf-8"))
    with CATALOG.open(encoding="utf-8") as f:
        catalog = {r["component_id"]: r for r in csv.DictReader(f)}

    checks, warnings = [], []

    def check(name, ok, detail=""):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    # 1. every raw row is accounted for exactly once
    n_dup = len(validation.get("duplicates", []))
    check("row accounting", len(raw_rows) == len(clean_rows) + len(rejected) + n_dup,
          f"raw {len(raw_rows)} = accepted {len(clean_rows)} + rejected {len(rejected)} + duplicates {n_dup}")

    # 2. every accepted row traces to its raw line with the same number and date
    bad = []
    for c in clean_rows:
        raw = raw_by_line.get(int(c["raw_line"]))
        if raw is None:
            bad.append(f"line {c['raw_line']} missing from raw file")
            continue
        raw_val = float(raw["result"].replace(",", "").strip())
        if not _close(raw_val, float(c["value"])):
            bad.append(f"line {c['raw_line']}: raw {raw['result']} vs clean {c['value']}")
        names = {catalog[c["component_id"]]["name"].lower(), c["component_id"],
                 *[a.lower().strip() for a in catalog[c["component_id"]]["aliases"].split("|")]}
        raw_name = raw["component"].lower().strip()
        if raw_name not in names and not any(n in raw_name for n in names if len(n) > 4):
            bad.append(f"line {c['raw_line']}: raw name '{raw['component']}' not obviously {c['component_id']}")
    check("accepted rows trace to raw file", not bad, "; ".join(bad[:10]) or f"{len(clean_rows)} rows traced")

    # 3. accepted rows obey bounds, category and release-status rules
    bad = []
    for c in clean_rows:
        t, comp, v = tests[c["test_id"]], catalog[c["component_id"]], float(c["value"])
        if not t["bounds"][0] <= v <= t["bounds"][1]:
            bad.append(f"line {c['raw_line']} out of bounds")
        if t["category"] != comp["category"]:
            bad.append(f"line {c['raw_line']} category mismatch")
        if (comp["status"] == "upcoming") != (c["data_origin"] == "projected"):
            bad.append(f"line {c['raw_line']} origin '{c['data_origin']}' vs status '{comp['status']}'")
    check("accepted rows obey rules", not bad, "; ".join(bad[:10]) or "bounds, category and status all fine")

    # 4. recalculate every result from the database + this batch
    ms = [dict(m) for m in clean_rows]
    if DB_PATH.exists():
        with closing(sqlite3.connect(DB_PATH)) as con:
            con.row_factory = sqlite3.Row
            ms += [dict(r) for r in con.execute("SELECT component_id, test_id, value, samples, data_origin FROM measurements")]
    prio = scoring["rules"]["origin_priority"]
    best = {}
    for m in ms:
        k = (m["component_id"], m["test_id"])
        best[k] = min(best.get(k, 99), prio.index(m["data_origin"]))
    ms = [m for m in ms if prio.index(m["data_origin"]) == best[(m["component_id"], m["test_id"])]]
    sums = defaultdict(lambda: [0.0, 0])
    for m in ms:
        k = (m["component_id"], m["test_id"])
        sums[k][0] += float(m["value"]) * int(m["samples"])
        sums[k][1] += int(m["samples"])
    mine = {k: s / n for k, (s, n) in sums.items()}
    for d in tests_cfg["derived"]:
        for cid in catalog:
            a, b = mine.get((cid, d["numerator"])), mine.get((cid, d["denominator"]))
            if a and b:
                mine[(cid, d["test_id"])] = a / b * d["scale"]
    staged_vals = {(r["component_id"], r["test_id"]): float(r["value"]) for r in results}
    diff = [f"{k}: staged {staged_vals.get(k)} vs check {mine.get(k)}" for k in set(mine) | set(staged_vals)
            if not _close(staged_vals.get(k), mine.get(k))]
    check("results recalculated independently", not diff, "; ".join(diff[:10]) or f"{len(mine)} results match")

    # 5. indices: recompute and confirm each reference part scores exactly 100
    diff, ref_bad = [], []
    for r in results:
        t = tests[r["test_id"]]
        ref_id = scoring["reference_parts"][catalog[r["component_id"]]["category"]]["component_id"]
        ref_v = mine.get((ref_id, r["test_id"]))
        exp = None
        if ref_v and t["group"] != "input":
            v = mine[(r["component_id"], r["test_id"])]
            exp = 100 * v / ref_v if t["higher_is_better"] else 100 * ref_v / v
            exp = min(exp, scoring["rules"]["index_cap"])
        if not _close(_f(r["index"]), exp):
            diff.append(f"{r['component_id']}/{r['test_id']}: {r['index']} vs {exp}")
        if r["component_id"] == ref_id and exp is not None and not _close(exp, 100.0):
            ref_bad.append(r["test_id"])
    check("test indices recalculated", not diff, "; ".join(diff[:10]) or "all indices match")
    check("reference parts score 100", not ref_bad, ", ".join(ref_bad) or "every reference index is 100")

    # 6. overall scores with the default weights
    w = scoring["default_weights"]
    grp = defaultdict(lambda: defaultdict(list))
    for r in results:
        if r["index"] and tests[r["test_id"]]["group"] in w:
            grp[r["component_id"]][tests[r["test_id"]]["group"]].append(float(r["index"]))
    diff = []
    for s in scores:
        g = {k: sum(v) / len(v) for k, v in grp[s["component_id"]].items()}
        exp = sum(w[k] * g[k] for k in g) / sum(w[k] for k in g)
        if not _close(float(s["overall_score"]), exp):
            diff.append(f"{s['component_id']}: {s['overall_score']} vs {exp:.4f}")
    check("overall scores recalculated", not diff, "; ".join(diff[:10]) or f"{len(scores)} scores match")

    # 7. no rejected row slipped into the clean data
    rej_lines = {r["raw_line"] for r in rejected}
    leaked = [c["raw_line"] for c in clean_rows if c["raw_line"] in rej_lines]
    check("no rejected row was accepted", not leaked, ", ".join(leaked) or "none")

    # warnings: things a reviewer should look at but that are not errors
    for s in scores:
        o = float(s["overall_score"])
        if o > 300 or o < 20:
            warnings.append(f"{s['component_id']} overall {o:.0f} is far from the reference (100); check its inputs")
    for r in results:
        if int(r["samples"]) < scoring["rules"]["thin_samples"] and r["data_origin"] != "projected":
            warnings.append(f"{r['component_id']}/{r['test_id']} rests on only {r['samples']} sample(s)")

    passed = all(c["passed"] for c in checks)
    log.save_json("04_verify.json", {"passed": passed, "checks": checks, "warnings": warnings})
    log.write("4a-verify", f"{'PASSED' if passed else 'FAILED'}: {sum(c['passed'] for c in checks)}/{len(checks)} "
                           f"checks, {len(warnings)} warning(s)", actor="verify-script")
    for c in checks:
        if not c["passed"]:
            log.write("4a-verify", f"FAILED {c['check']}: {c['detail']}", actor="verify-script")
    return 0 if passed else 2
