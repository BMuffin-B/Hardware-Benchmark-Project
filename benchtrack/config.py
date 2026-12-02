"""Paths and loaders for the reference data and published scoring rules."""
from __future__ import annotations

import csv
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
CATALOG = ROOT / "data" / "reference" / "components.csv"
TESTS_FILE = ROOT / "config" / "tests.json"
SCORING_FILE = ROOT / "config" / "scoring.json"
# Overridable for testing, so tests never touch the real database or run logs
DB_PATH = Path(os.environ.get("BENCHTRACK_DB", ROOT / "data" / "benchmarks.db"))
RUNS_DIR = Path(os.environ.get("BENCHTRACK_RUNS", ROOT / "work" / "runs"))

RAW_COLUMNS = ["batch_id", "submitted_at", "component", "test", "result", "unit",
               "samples", "test_date", "settings", "source", "data_origin", "notes"]
REQUIRED_COLUMNS = ["component", "test", "result", "samples", "test_date", "source", "data_origin"]


def norm_key(text: str) -> str:
    """Lower-case, strip vendor words and punctuation so name variants match."""
    t = (text or "").lower().strip()
    t = re.sub(r"\b(nvidia|geforce|amd|radeon|intel|apple)\b", " ", t)
    t = re.sub(r"(\d+)\s*gb\b", r"\1gb", t)
    return re.sub(r"[^a-z0-9]+", "", t)


def load_catalog() -> dict[str, dict]:
    with CATALOG.open(encoding="utf-8") as f:
        return {r["component_id"]: r for r in csv.DictReader(f)}


def component_lookup(catalog: dict[str, dict]) -> dict[str, str]:
    """Map every normalised name and alias to a component_id. Ambiguous keys are dropped."""
    seen: dict[str, set[str]] = {}
    for cid, r in catalog.items():
        for name in [r["name"], cid, *r["aliases"].split("|")]:
            if name.strip():
                seen.setdefault(norm_key(name), set()).add(cid)
    return {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}


def load_tests() -> tuple[dict[str, dict], dict[str, dict]]:
    data = json.loads(TESTS_FILE.read_text(encoding="utf-8"))
    return {t["test_id"]: t for t in data["tests"]}, {t["test_id"]: t for t in data["derived"]}


def test_lookup(tests: dict[str, dict]) -> dict[str, str]:
    out = {}
    for tid, t in tests.items():
        for name in [tid, t["label"], *t.get("aliases", [])]:
            out[norm_key(name)] = tid
    return out


def load_scoring() -> dict:
    return json.loads(SCORING_FILE.read_text(encoding="utf-8"))
