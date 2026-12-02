# Review of 20261130-140738_bench_blender-opendata_2026-11-30
VERDICT: PASS

## Verify script
8/8 checks passed; warnings: none. (Row accounting: raw 17 = 17 accepted + 0 rejected + 0 duplicates; 125 results, all indices and 17 overall scores recalculated and matching; reference parts score 100.)
Raw file sha256 recomputed (b668bd87...71547fa) and it matches staged.json, so the raw file has not changed since staging.

## Hand checks
- raw line 10 (CPU): Intel Core Ultra 9 285K / cpu_blender / 562.02 samples/min / 280 samples / 2026-10-22 -> 02_clean.csv intel-ultra9-285k / cpu_blender / 562.02 / 280 / 2026-10-22. Matches.
- raw line 5 (GPU): NVIDIA GeForce RTX 4090 / gpu_blender / 11061.46 / 527 / 2026-10-15 -> 02_clean.csv nv-rtx4090 / gpu_blender / 11061.46 / 527 / 2026-10-15. Matches.
- raw line 2 (largest value): NVIDIA GeForce RTX 5090 / gpu_blender / 14966.13 / 1556 / 2026-11-22 -> 02_clean.csv nv-rtx5090 / gpu_blender / 14966.13 / 1556 / 2026-11-22. Matches.
- index: nv-rtx5090/gpu_blender = 100 x 14966.13 / 6173.52 (ref nv-rtx5070) = 242.42, capped at 200 (staged: index_uncapped 242.42, index 200). Matches.
- index: intel-ultra9-285k/cpu_blender = 100 x 562.02 / 477.95 (ref intel-ultra7-265k) = 117.59 (staged: 117.59). Matches.
- index: nv-rtx4090/gpu_blender = 100 x 11061.46 / 6173.52 = 179.18 (staged: 179.18). Matches.
- Open-data medians, recomputed from data/sources/blender-opendata/opendata-2026-11-30-000000+0000/runs_extract.csv (filter by component_id, median of run_score):
  - nv-rtx5090: 1556 runs, median 14966.13 (raw: 14966.13, samples 1556). Matches.
  - apple-m5-max: 8 runs, median 606.52 (raw: 606.52, samples 8). Matches.
  - I recomputed the other 15 parts too, and all medians and run counts match the raw file. Each part has one backend only (OPTIX for NVIDIA, HIP for AMD GPUs, CPU for CPUs) and all runs are Blender 4.5. The raw test_date is the date of the latest run in the extract.
- manifest.json names the licence as "CC0 1.0 Universal (see LICENSE.txt)", and LICENSE.txt is the CC0 1.0 text. Source URL and snapshot sha256 are recorded.

## Things a person should know
- Apple M5 Max is a released part, and its result comes from only 8 Open Data runs (range 580.91-630.71). That is above the thin_samples threshold of 3, but it is still a small sample. Its overall score is also partial (no gaming test).
- All 8 gpu_blender results show set_aside = 1. For each GPU, the older review-approx Blender row already in the database now does not count, because origin_priority ranks open-data above it. This is how origin_priority is meant to work, but it is why GPU scores move (for example RTX 4090 -7.3, RX 9070 XT -5.5).
- The largest overall change is RTX 4090 at -7.3 points, which is under the 10-point flag. No part moved more than 10 points.
- RTX 5090 Blender is capped at 200 (uncapped 242.4).
- 0 rejected rows (0%). No projected values. No instruction-like text in the raw file or the run outputs. The notes column only says that some variants are merged (RX 9060 XT 8/16 GB, M5 Max and M4 Max core configurations).
- The rows for merged variants mix configurations. For example, rx9060xt16 includes 8 GB cards, and M4 Max includes both the 14-core and 16-core versions. The raw notes say so openly.
- manifest.json (main part set) has no explicit "runs_extract" key, unlike manifest_legacy-budget.json. runs_extract.csv sits next to it and matches it exactly. This is a small documentation gap, not a data error.
