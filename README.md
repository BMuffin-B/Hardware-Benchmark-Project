# Hardware Benchmark Tracker

Compares graphics cards, processors and Mac chips (current, previous-generation and upcoming) on benchmark results, specs and price,
with a scoring method you can see and change. Built for students and first-time PC builders who want the best-value part for a budget.

> **Data:** Blender rendering scores (GPU and CPU) are **real public data** from [Blender Open Data](https://opendata.blender.org/)
> (CC0 licence). All other benchmark figures are **demo values**: rounded approximations of figures that are easy to find in public
> reviews, plus rumour-based projections for unreleased parts. Specs come from manufacturer pages (linked in the catalog).

## Importing real data from Blender Open Data

1. Download `opendata-latest.zip` (~100 MB) from https://opendata.blender.org/snapshots/ to a folder **outside** this project.
2. `.venv\Scripts\python tools/import_blender_opendata.py <path\to\opendata-latest.zip> --dry-run` to preview the medians.
   Add `--set legacy-budget` for the older GeForce cards and budget CPUs (the parts are listed in `PART_SETS` in the script).
3. Run it without `--dry-run`. It writes `data/raw/bench_blender-opendata_<date>.csv` and, in `data/sources/blender-opendata/<snapshot>/`,
   the licence, a manifest (URL, sha256, filters) and `runs_extract.csv` (one row per run used, so every median can be recomputed).
4. Run the workflow on the new raw file like any other batch.

Where open data exists for a part and test, demo values for that test are set aside (`rules.origin_priority` in `config/scoring.json`).

## Set up (once)

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt        # Windows
```

For the dashboard test step you also need Google Chrome and Node.js LTS (for `npx`), then the Chrome DevTools MCP server.
This project includes `.mcp.json`; or follow `Final_Project_Chrome_DevTools_MCP_Guide.pdf`. Check with `/mcp` in Claude Code.

## Run the workflow

In Claude Code, from this folder:

```
/refresh-dashboard data/raw/bench_2026-11-01.csv
```

Then run it on the next batches, one at a time:
`data/raw/bench_blender-opendata_2026-11-30.csv` (real Blender data for the 17 current parts),
`data/raw/bench_blender-opendata-legacy-budget_2026-11-30.csv` (real Blender data for 50 older GeForce cards and budget CPUs)
and `data/raw/bench_2026-11-15.csv`.
To see the workflow stop safely, try `data/raw/bench_2026-11-22_broken-test.csv`.

What happens (each step writes to `work/runs/<run_id>/run.log`):

| Step | Who | Output in the run folder |
|---|---|---|
| 1 Check the file: columns, planted instructions | pipeline | `01_validation.json` |
| 2 Clean rows: match names, parse numbers and dates, drop duplicates, reject bad rows with a reason | pipeline | `02_clean.csv`, `02_rejected.csv` |
| 3 Score: combine with published data, index against reference parts | pipeline | `03_results.csv`, `03_scores.csv`, `summary.md`, `staged.json` |
| 4a Independent recalculation | verify script | `04_verify.json` |
| 4b Review: hand checks, PASS/FAIL | **figure-reviewer** subagent | `review.md` |
| 5 A person approves, then publish to SQLite | you + pipeline | `05_publish.json`, `data/benchmarks.db` |
| 6 Open the dashboard, screenshot, check errors and date | **dashboard-tester** subagent + Chrome DevTools MCP | `dashboard.png` |

The workflow stops (exit code 2) when the file has text that looks like instructions to an agent, more than 25% of rows are bad,
the file was already published, or the review has not passed. Publishing needs `VERDICT: PASS` and a named approver.

You can also run the steps by hand:

```
.venv\Scripts\python -m benchtrack.pipeline stage data/raw/bench_2026-11-01.csv
.venv\Scripts\python -m benchtrack.pipeline verify work/runs/<run_id>
.venv\Scripts\python -m benchtrack.pipeline publish work/runs/<run_id> --approved-by "Your Name"
.venv\Scripts\python -m benchtrack.pipeline status
```

## Open the dashboard

```
.venv\Scripts\streamlit run dashboard/app.py
```

It opens at http://localhost:8501. It reads `data/benchmarks.db` (publish at least one run first), plus, read only, the
per-run Blender Open Data extracts in `data/sources/blender-opendata/` for the "how much real runs vary" chart.

The page has four tabs at the top: **Best value for your budget** (headline picks, chart, ranking), **Compare … head to head**
(pick 2 to 4 parts: scores, ranks, badges, every test side by side, % faster or slower, run spread, specs),
**How the score is worked out** and **Where the data comes from**.

In the first tab, "Where does a part stand against the competition?" shows a part's speed rank among all released parts, the low / average / high
range, a score per kind of task, and the spread of its real Blender runs.

## Live app

**https://hardware-benchmark-dashboard.streamlit.app/** (Streamlit Community Cloud, deployed from `main`, reads the class
MySQL database). Every push to `main` redeploys it. If nobody has opened it for a while it sleeps; the link then shows
a button to wake it, which takes about a minute.

## Cloud database (bonus, Stage 2)

The dashboard reads the class MySQL database when `.streamlit/secrets.toml` has the five `DB_` values, and the local
SQLite file otherwise. The workflow scripts read the same login from `.env`. Neither file is committed.

```
.venv\Scripts\python tools/check_cloud_db.py     # read only: SELECT USER(), DATABASE() and the table list
.venv\Scripts\python tools/copy_to_cloud.py      # copy the published local data to the class database, compare row counts
```

After a person approves a run, `benchtrack.pipeline publish` also copies the data to the class database and logs the
row counts (skipped if `.env` is empty or `BENCHTRACK_DB` points at a test database). In the cloud copy the approver's
name is stored as "Team Member"; the name stays in the local database and run logs.

## Where things are

- `data/raw/` incoming batches, never edited · `data/reference/components.csv` the 20 parts and their specs, with sources
- `config/tests.json` tests, units and plausible ranges · `config/scoring.json` reference parts, default weights and the reasons
- `benchtrack/` workflow code · `dashboard/app.py` dashboard · `.claude/` slash command and subagents · `CLAUDE.md` agent rules
- `decisions.md` main design choices · `tools/make_demo_data.py` how the demo raw files were generated

## The 20 parts

| Brand | Current | Previous | Upcoming (projected) |
|---|---|---|---|
| NVIDIA GPUs | RTX 5090, RTX 5080, RTX 5070 | RTX 4090 | RTX 5080 SUPER |
| AMD GPUs | RX 9070 XT, RX 9070, RX 9060 XT 16GB | RX 7900 XTX | |
| Intel CPUs | Core Ultra 9 285K, Core Ultra 7 265K | Core i9-14900K | Nova Lake-S 52-core flagship |
| AMD CPUs | Ryzen 9 9950X3D, Ryzen 7 9800X3D | Ryzen 7 7800X3D | Zen 6 (Olympic Ridge) flagship |
| Apple chips | M5, M5 Max | M4 Max | |

Plus 50 parts with real Blender results only: GeForce GTX 1050 Ti to RTX 4080 SUPER (33 cards, 2016-2024) and
17 desktop CPUs with a launch price of $300 or less (Ryzen 5 3600 to Ryzen 5 9600X, Core i3-12100 to Core i5-14400).

On the dashboard, **Compare by** ranks every part on one test (use Blender to compare all 70 parts fairly),
**Release years** filters by launch year, and the ranking and chart can be ordered or plotted by release date.
