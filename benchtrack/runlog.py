"""Run folder and step log: work/runs/<run_id>/run.log"""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path


class RunLog:
    def __init__(self, run_dir: Path):
        self.dir = run_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = run_dir / "run.log"

    def write(self, step: str, message: str, actor: str = "pipeline") -> None:
        line = f"{datetime.now().isoformat(timespec='seconds')} | {actor:<15} | {step:<12} | {message}"
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(line)

    def save_json(self, name: str, data) -> Path:
        p = self.dir / name
        p.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        return p

    def save_csv(self, name: str, rows: list[dict], columns: list[str] | None = None) -> Path:
        p = self.dir / name
        columns = columns or (list(rows[0].keys()) if rows else ["(none)"])
        with p.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        return p
