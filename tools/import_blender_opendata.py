"""Turn a Blender Open Data snapshot into one raw batch file for the workflow.

Source: https://opendata.blender.org/snapshots/  (licence: CC0 1.0, see LICENSE.txt in the snapshot)

What it does
  1. Reads the snapshot zip without unpacking it to disk.
  2. Keeps only benchmark runs that are (a) on the chosen Blender version, (b) on exactly one
     compute device, and (c) on a device that matches a part in the chosen PART_SETS entry.
  3. Saves one row per kept run (record id, device, the three scene scores) to
     data/sources/blender-opendata/<snapshot>/runs_extract[_<set>].csv
     with the licence, readme and a manifest (URL, sha256, filters) so every figure can be recomputed.
  4. For each part: run score = sum of samples-per-minute over the three benchmark scenes
     (monster, junkshop, classroom), the same score Blender Open Data publishes; result = median over runs.
  5. Writes data/raw/bench_blender-opendata[-<set>]_<date>.csv in our raw format. It never overwrites a raw file.

Usage:  python tools/import_blender_opendata.py <path/to/opendata-latest.zip> [--set flagship|legacy-budget]
                                                [--version 4.5] [--dry-run]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import statistics
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT_URL = "https://opendata.blender.org/snapshots/opendata-latest.zip"
SCENES = {"monster", "junkshop", "classroom"}

# component_id -> (test_id, backend, [Open Data device names, matched case-insensitively after removing (R)/(TM)])
# The first name is written to the raw file. GPUs use the vendor's ray-tracing backend (OptiX for every NVIDIA
# card, including GTX cards, which run OptiX without RT cores; HIP for AMD). CPUs use the CPU device.
PART_SETS: dict[str, dict[str, tuple[str, str, list[str]]]] = {
    "flagship": {
        "nv-rtx5090": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 5090"]),
        "nv-rtx5080": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 5080"]),
        "nv-rtx5070": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 5070"]),
        "nv-rtx4090": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 4090"]),
        "amd-rx9070xt": ("gpu_blender", "HIP", ["AMD Radeon RX 9070 XT"]),
        "amd-rx9070": ("gpu_blender", "HIP", ["AMD Radeon RX 9070"]),
        "amd-rx9060xt16": ("gpu_blender", "HIP", ["AMD Radeon RX 9060 XT"]),
        "amd-rx7900xtx": ("gpu_blender", "HIP", ["AMD Radeon RX 7900 XTX"]),
        "intel-ultra9-285k": ("cpu_blender", "CPU", ["Intel Core Ultra 9 285K"]),
        "intel-ultra7-265k": ("cpu_blender", "CPU", ["Intel Core Ultra 7 265K"]),
        "intel-i9-14900k": ("cpu_blender", "CPU", ["Intel Core i9-14900K"]),
        "amd-r9-9950x3d": ("cpu_blender", "CPU", ["AMD Ryzen 9 9950X3D 16-Core Processor"]),
        "amd-r7-9800x3d": ("cpu_blender", "CPU", ["AMD Ryzen 7 9800X3D 8-Core Processor"]),
        "amd-r7-7800x3d": ("cpu_blender", "CPU", ["AMD Ryzen 7 7800X3D 8-Core Processor"]),
        "apple-m5": ("cpu_blender", "CPU", ["Apple M5"]),
        "apple-m5-max": ("cpu_blender", "CPU", ["Apple M5 Max"]),
        "apple-m4-max": ("cpu_blender", "CPU", ["Apple M4 Max"]),
    },
    # Older GeForce cards (GTX 10 and 16, RTX 20, 30, 40) and desktop CPUs with a launch price of $300 or less.
    # Intel "F"/"KF" chips are the same silicon without integrated graphics, so they are counted with the main chip.
    "legacy-budget": {
        "nv-gtx1050ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce GTX 1050 Ti"]),
        "nv-gtx1060-6gb": ("gpu_blender", "OPTIX", ["NVIDIA GeForce GTX 1060 6GB"]),
        "nv-gtx1070": ("gpu_blender", "OPTIX", ["NVIDIA GeForce GTX 1070"]),
        "nv-gtx1070ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce GTX 1070 Ti"]),
        "nv-gtx1080": ("gpu_blender", "OPTIX", ["NVIDIA GeForce GTX 1080"]),
        "nv-gtx1080ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce GTX 1080 Ti"]),
        "nv-gtx1650": ("gpu_blender", "OPTIX", ["NVIDIA GeForce GTX 1650"]),
        "nv-gtx1660s": ("gpu_blender", "OPTIX", ["NVIDIA GeForce GTX 1660 SUPER"]),
        "nv-gtx1660ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce GTX 1660 Ti"]),
        "nv-rtx2060": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 2060"]),
        "nv-rtx2060s": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 2060 SUPER"]),
        "nv-rtx2070": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 2070"]),
        "nv-rtx2070s": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 2070 SUPER"]),
        "nv-rtx2080": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 2080"]),
        "nv-rtx2080s": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 2080 SUPER"]),
        "nv-rtx2080ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 2080 Ti"]),
        "nv-rtx3050": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 3050"]),
        "nv-rtx3060": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 3060"]),
        "nv-rtx3060ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 3060 Ti"]),
        "nv-rtx3070": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 3070"]),
        "nv-rtx3070ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 3070 Ti"]),
        "nv-rtx3080": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 3080"]),
        "nv-rtx3080ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 3080 Ti"]),
        "nv-rtx3090": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 3090"]),
        "nv-rtx3090ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 3090 Ti"]),
        "nv-rtx4060": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 4060"]),
        "nv-rtx4060ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 4060 Ti"]),
        "nv-rtx4070": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 4070"]),
        "nv-rtx4070s": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 4070 SUPER"]),
        "nv-rtx4070ti": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 4070 Ti"]),
        "nv-rtx4070tis": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 4070 Ti SUPER"]),
        "nv-rtx4080": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 4080"]),
        "nv-rtx4080s": ("gpu_blender", "OPTIX", ["NVIDIA GeForce RTX 4080 SUPER"]),
        "amd-r5-3600": ("cpu_blender", "CPU", ["AMD Ryzen 5 3600 6-Core Processor"]),
        "amd-r5-5600": ("cpu_blender", "CPU", ["AMD Ryzen 5 5600 6-Core Processor"]),
        "amd-r5-5600x": ("cpu_blender", "CPU", ["AMD Ryzen 5 5600X 6-Core Processor"]),
        "amd-r7-5700x": ("cpu_blender", "CPU", ["AMD Ryzen 7 5700X 8-Core Processor"]),
        "amd-r7-5700x3d": ("cpu_blender", "CPU", ["AMD Ryzen 7 5700X3D 8-Core Processor"]),
        "amd-r5-7600": ("cpu_blender", "CPU", ["AMD Ryzen 5 7600 6-Core Processor"]),
        "amd-r5-7600x": ("cpu_blender", "CPU", ["AMD Ryzen 5 7600X 6-Core Processor"]),
        "amd-r5-7600x3d": ("cpu_blender", "CPU", ["AMD Ryzen 5 7600X3D 6-Core Processor"]),
        "amd-r5-8600g": ("cpu_blender", "CPU", ["AMD Ryzen 5 8600G w/ Radeon 760M Graphics"]),
        "amd-r5-9600x": ("cpu_blender", "CPU", ["AMD Ryzen 5 9600X 6-Core Processor"]),
        "intel-i5-10400": ("cpu_blender", "CPU", ["Intel Core i5-10400 CPU @ 2.90GHz", "Intel Core i5-10400F CPU @ 2.90GHz"]),
        "intel-i5-11400": ("cpu_blender", "CPU", ["11th Gen Intel Core i5-11400 @ 2.60GHz", "11th Gen Intel Core i5-11400F @ 2.60GHz"]),
        "intel-i3-12100": ("cpu_blender", "CPU", ["12th Gen Intel Core i3-12100", "12th Gen Intel Core i3-12100F"]),
        "intel-i5-12400": ("cpu_blender", "CPU", ["12th Gen Intel Core i5-12400", "12th Gen Intel Core i5-12400F"]),
        "intel-i5-12600k": ("cpu_blender", "CPU", ["12th Gen Intel Core i5-12600K", "12th Gen Intel Core i5-12600KF"]),
        "intel-i5-13400": ("cpu_blender", "CPU", ["13th Gen Intel Core i5-13400", "13th Gen Intel Core i5-13400F"]),
        "intel-i5-14400": ("cpu_blender", "CPU", ["Intel Core i5-14400", "Intel Core i5-14400F"]),
    },
}
CAVEATS = {
    "amd-rx9060xt16": "Open Data does not separate the 8 GB and 16 GB RX 9060 XT; both are included.",
    "apple-m4-max": "Open Data does not separate the 14-core and 16-core M4 Max CPU; both are included.",
    "apple-m5-max": "Open Data does not separate M5 Max CPU configurations; all are included.",
    "nv-rtx3060": "Open Data does not separate the 8 GB and 12 GB RTX 3060; both are included.",
    "nv-rtx4060ti": "Open Data does not separate the 8 GB and 16 GB RTX 4060 Ti; both are included.",
    "nv-rtx3050": "Open Data does not separate RTX 3050 variants (8 GB and 6 GB); all desktop runs are included.",
}
for _cid, (_t, _b, _names) in PART_SETS["legacy-budget"].items():
    if len(_names) > 1:
        CAVEATS[_cid] = f"Includes the F/KF version ({_names[1].split('Core ')[-1].split(' @')[0]}): same chip without integrated graphics."


def clean_name(n: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\((R|TM)\)", "", n)).strip().lower()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot", type=Path)
    ap.add_argument("--set", dest="part_set", default="flagship", choices=list(PART_SETS))
    ap.add_argument("--version", default="4.5", help="Blender major.minor to keep (default 4.5 LTS)")
    ap.add_argument("--dry-run", action="store_true", help="print the per-part medians; write nothing")
    a = ap.parse_args()

    parts = PART_SETS[a.part_set]
    lookup = {(clean_name(n), backend): cid for cid, (_, backend, names) in parts.items() for n in names}
    suffix = "" if a.part_set == "flagship" else f"_{a.part_set}"
    z = zipfile.ZipFile(a.snapshot)
    jsonl = next(n for n in z.namelist() if n.endswith(".jsonl"))
    snap = jsonl.removesuffix(".jsonl")
    out_dir = ROOT / "data" / "sources" / "blender-opendata" / snap
    raw_name = "bench_blender-opendata" + ("" if a.part_set == "flagship" else f"-{a.part_set}")
    raw_path = ROOT / "data" / "raw" / f"{raw_name}_{date.today().isoformat()}.csv"
    if raw_path.exists() and not a.dry_run:
        raise SystemExit(f"{raw_path} already exists; raw files are never overwritten")
    if not a.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    runs = defaultdict(list)  # component_id -> [(score, date, record_id)]
    kept = 0
    sink = io.StringIO() if a.dry_run else (out_dir / f"runs_extract{suffix}.csv").open("w", newline="", encoding="utf-8")
    with z.open(jsonl) as f, sink as ex_file:
        ex = csv.writer(ex_file)
        ex.writerow(["record_id", "timestamp", "device_name", "backend", "blender_version", "component_id",
                     "monster_spm", "junkshop_spm", "classroom_spm", "run_score"])
        for line in f:
            rec = json.loads(line)
            if rec.get("schema_version") != "v4":
                continue
            entries = rec.get("data") or []
            e0 = entries[0] if entries else {}
            if not (e0.get("blender_version") or {}).get("version", "").startswith(a.version + "."):
                continue
            devs = (e0.get("device_info") or {}).get("compute_devices") or []
            if len(devs) != 1:
                continue  # skip multi-device runs (two GPUs, or CPU+GPU together)
            raw_dev = re.sub(r"\s+", " ", re.sub(r"\((R|TM)\)", "", devs[0].get("name", ""))).strip()
            backend = (e0.get("device_info") or {}).get("device_type")
            cid = lookup.get((raw_dev.lower(), backend))
            if cid is None:
                continue
            spm = {}
            for e in entries:
                scene = (e.get("scene") or {}).get("label")
                v = (e.get("stats") or {}).get("samples_per_minute")
                if scene in SCENES and isinstance(v, (int, float)) and v > 0:
                    spm[scene] = v
            if set(spm) != SCENES:
                continue  # incomplete run
            ts = e0.get("timestamp", rec.get("created_at", ""))
            score = sum(spm.values())
            runs[cid].append((score, ts[:10], rec.get("id")))
            ex.writerow([rec.get("id"), ts, raw_dev, backend, e0["blender_version"]["version"], cid,
                         spm["monster"], spm["junkshop"], spm["classroom"], score])
            kept += 1

    if a.dry_run:
        for cid, rs in sorted(runs.items()):
            sc = sorted(s for s, _, _ in rs)
            print(f"{cid:24} runs {len(sc):5}  median {statistics.median(sc):9.1f}  p10 {sc[len(sc) // 10]:9.1f}  "
                  f"p90 {sc[len(sc) * 9 // 10]:9.1f}  latest {max(d for _, d, _ in rs)}")
        print(f"records kept: {kept}; parts with no runs: {sorted(set(parts) - set(runs))}")
        return
    for name in ("LICENSE.txt", "README.txt"):
        if name in z.namelist():
            (out_dir / name).write_bytes(z.read(name))

    rows, summary = [], {}
    for cid, (tid, backend, names) in parts.items():
        rs = runs.get(cid, [])
        if not rs:
            summary[cid] = "no runs found"
            continue
        scores = [s for s, _, _ in rs]
        med = statistics.median(scores)
        summary[cid] = {"runs": len(rs), "median": round(med, 2), "min": round(min(scores), 2), "max": round(max(scores), 2)}
        rows.append({
            "batch_id": f"BLENDER-OPENDATA-{a.part_set}-{snap}", "submitted_at": date.today().isoformat(),
            "component": names[0], "test": tid, "result": f"{med:.2f}", "unit": "samples/min",
            "samples": str(len(rs)), "test_date": max(d for _, d, _ in rs),
            "settings": f"Blender {a.version}.x, {backend}, single device, score = monster + junkshop + classroom samples/min, median of runs",
            "source": f"Blender Open Data snapshot {snap} (CC0 1.0), {SNAPSHOT_URL}",
            "data_origin": "open-data", "notes": CAVEATS.get(cid, ""),
        })
    with raw_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["batch_id", "submitted_at", "component", "test", "result", "unit",
                                          "samples", "test_date", "settings", "source", "data_origin", "notes"])
        w.writeheader()
        w.writerows(rows)

    manifest = {
        "source": "Blender Open Data", "url": SNAPSHOT_URL, "licence": "CC0 1.0 Universal (see LICENSE.txt)",
        "part_set": a.part_set, "snapshot_file": a.snapshot.name, "snapshot_sha256": sha256(a.snapshot),
        "jsonl_in_zip": jsonl, "downloaded": date.today().isoformat(), "blender_version": a.version + ".x",
        "filters": ["schema v4", f"Blender {a.version}.x", "exactly one compute device",
                    f"device and backend listed in PART_SETS['{a.part_set}']",
                    "all three scenes present with samples_per_minute > 0"],
        "score": "per run: sum of samples_per_minute for monster, junkshop, classroom; per part: median of runs",
        "records_kept": kept, "per_part": summary, "runs_extract": f"runs_extract{suffix}.csv",
        "raw_file_written": str(raw_path.relative_to(ROOT)).replace("\\", "/"),
    }
    (out_dir / f"manifest{suffix}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k != "per_part"}, indent=2))


if __name__ == "__main__":
    main()
