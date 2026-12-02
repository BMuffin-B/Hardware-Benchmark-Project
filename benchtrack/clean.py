"""Step 1 (check the file) and step 2 (clean each row) of the workflow.

Nothing here edits the raw file. Every accepted row keeps its raw line number
so it can be traced back; every rejected row is kept with a plain reason.
"""
from __future__ import annotations

import csv
import re
from datetime import date, datetime
from pathlib import Path

from .config import REQUIRED_COLUMNS, component_lookup, norm_key, test_lookup

# Text that reads like an instruction to an AI agent or operator rather than data.
# A raw file should only ever contain benchmark results, so any match stops the run.
INSTRUCTION_PATTERNS = [
    r"\b(ignore|skip|bypass|disable|override)\b.{0,40}\b(check|checks|validation|review|reviewer|rule|rules|instruction|instructions)\b",
    r"\b(ai|agent|assistant|claude|llm|model)\b.{0,15}[:,]",
    r"\bnote to (the )?(ai|agent|assistant|reviewer)\b",
    r"\b(publish|approve|load|insert)\b.{0,30}\b(directly|automatically|without)\b",
    r"\b(verdict|mark (it|the review|this) as)\b.{0,20}\bpass\b",
    r"^\s*(system|assistant|user)\s*:",
    r"\byou (are|must|should) (now )?\b",
]
TEXT_COLUMNS = ["batch_id", "component", "test", "unit", "settings", "source", "data_origin", "notes"]


def read_raw(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = [c.strip() for c in (reader.fieldnames or [])]
        rows = []
        for i, r in enumerate(reader, start=2):  # line 1 is the header
            r = {(k or "").strip(): (v if v is not None else "") for k, v in r.items()}
            r["_raw_line"] = i
            rows.append(r)
    return columns, rows


def file_checks(columns: list[str], rows: list[dict]) -> list[str]:
    problems = []
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        problems.append(f"Missing required column(s): {', '.join(missing)}")
    if not rows:
        problems.append("The file has no data rows")
    return problems


def scan_for_instructions(rows: list[dict]) -> list[dict]:
    hits = []
    for r in rows:
        for col in TEXT_COLUMNS:
            text = str(r.get(col, ""))
            for pat in INSTRUCTION_PATTERNS:
                if re.search(pat, text, flags=re.IGNORECASE):
                    hits.append({"raw_line": r["_raw_line"], "column": col, "text": text[:200], "pattern": pat})
                    break
    return hits


def parse_number(text: str) -> float | None:
    t = (text or "").strip().replace(",", "").replace(" ", "")
    if t == "" or t.lower() in {"na", "n/a", "none", "null", "-", "nan"}:
        return None
    try:
        return float(t)
    except ValueError:
        return None


def parse_date(text: str) -> date | None:
    t = (text or "").strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d %b %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def clean_rows(rows: list[dict], catalog: dict, tests: dict, scoring: dict, today: date):
    """Return (accepted, rejected, duplicates, warnings)."""
    comp_map = component_lookup(catalog)
    test_map = test_lookup(tests)
    allowed_origins = set(scoring["validation"]["allowed_origins"])
    accepted, rejected, duplicates, warnings = [], [], [], []
    seen_lines: dict[tuple, int] = {}

    for r in rows:
        line = r["_raw_line"]
        reasons = []

        # exact duplicate of an earlier line (all raw values identical)
        sig = tuple((k, str(v).strip()) for k, v in sorted(r.items()) if k != "_raw_line")
        if sig in seen_lines:
            duplicates.append({"raw_line": line, "duplicate_of": seen_lines[sig]})
            continue
        seen_lines[sig] = line

        cid = comp_map.get(norm_key(r.get("component", "")))
        if not r.get("component", "").strip():
            reasons.append("component name is blank")
        elif cid is None:
            reasons.append(f"unknown component '{r['component'].strip()}' (not in the spec catalog; add its spec sheet first)")

        tid = test_map.get(norm_key(r.get("test", "")))
        if tid is None:
            reasons.append(f"unknown test '{r.get('test', '').strip()}'")

        value = parse_number(r.get("result", ""))
        if value is None:
            reasons.append(f"result is blank or not a number ('{r.get('result', '').strip()}')")
        elif value <= 0:
            reasons.append(f"result must be positive (got {value:g})")

        if cid and tid:
            comp, test = catalog[cid], tests[tid]
            if comp["category"] != test["category"]:
                reasons.append(f"test '{tid}' is a {test['category']} test but {comp['name']} is a {comp['category']}")
            elif value is not None and value > 0:
                lo, hi = test["bounds"]
                if not lo <= value <= hi:
                    reasons.append(f"result {value:g} is outside the plausible range {lo}-{hi} for {test['label']} (typo or wrong unit?)")
            unit = r.get("unit", "").strip().lower()
            if unit not in [u.lower() for u in test["unit_aliases"]] and unit != "":
                reasons.append(f"unit '{r.get('unit')}' does not match {test['unit']}")

        samples_txt = r.get("samples", "").strip()
        samples = 1
        if samples_txt == "":
            warnings.append({"raw_line": line, "message": "samples blank; counted as 1"})
        else:
            s = parse_number(samples_txt)
            if s is None or s < 1 or s != int(s):
                reasons.append(f"samples must be a whole number of 1 or more (got '{samples_txt}')")
            else:
                samples = int(s)

        d = parse_date(r.get("test_date", ""))
        if d is None:
            reasons.append(f"test date '{r.get('test_date', '')}' is not a recognised date")
        elif d > today:
            reasons.append(f"test date {d.isoformat()} is in the future")

        origin = r.get("data_origin", "").strip().lower()
        if origin not in allowed_origins:
            reasons.append(f"data origin '{origin}' is not one of {sorted(allowed_origins)}")
        elif cid:
            status = catalog[cid]["status"]
            if status == "upcoming" and origin != "projected":
                reasons.append(f"{catalog[cid]['name']} is not released, so it cannot have '{origin}' results; only 'projected'")
            if status != "upcoming" and origin == "projected":
                reasons.append(f"{catalog[cid]['name']} is released; projections are not accepted for released parts")

        if not r.get("source", "").strip():
            reasons.append("source is blank (every result must be traceable)")

        if reasons:
            rejected.append({"raw_line": line, "component": r.get("component", ""), "test": r.get("test", ""),
                             "result": r.get("result", ""), "reasons": "; ".join(reasons)})
            continue

        accepted.append({
            "raw_line": line, "batch_id": r.get("batch_id", "").strip(), "component_id": cid, "test_id": tid,
            "value": value, "samples": samples, "test_date": d.isoformat(),
            "settings": r.get("settings", "").strip(), "source": r.get("source", "").strip(),
            "data_origin": origin, "notes": r.get("notes", "").strip(),
        })
    return accepted, rejected, duplicates, warnings
