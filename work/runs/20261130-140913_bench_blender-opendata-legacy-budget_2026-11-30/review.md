# Review of 20261130-140913_bench_blender-opendata-legacy-budget_2026-11-30
VERDICT: PASS

## Verify script
8/8 checks passed (row accounting 50 = 50 + 0 + 0, 50 rows traced, rules obeyed, 175 results / indices / 67 overall scores recalculated and matching, reference parts at 100, no rejected row accepted).
Warnings (9): overall scores of 3-13 for nv-gtx1050ti, gtx1060-6gb, gtx1070, gtx1070ti, gtx1080, gtx1080ti, gtx1650, gtx1660s, gtx1660ti. These are expected (GTX cards have no RT cores, so they are far slower in Blender's OptiX renderer) and were confirmed against the extract below.

## Hand checks
- raw line 7 (GPU): NVIDIA GeForce GTX 1080 Ti / gpu_blender / 821.26 samples/min / 63 samples / 2026-03-07 -> 02_clean nv-gtx1080ti, gpu_blender, 821.26, 63, 2026-03-07: matches
- raw line 37 (CPU): AMD Ryzen 5 5600X 6-Core Processor / cpu_blender / 151.25 / 241 samples / 2026-03-08 -> 02_clean amd-r5-5600x, cpu_blender, 151.25, 241, 2026-03-08: matches
- raw line 34 (largest value): NVIDIA GeForce RTX 4080 SUPER / gpu_blender / 8419.17 / 239 samples / 2026-10-15 -> 02_clean nv-rtx4080s, gpu_blender, 8419.17, 239, 2026-10-15: matches
- index: nv-gtx1080ti/gpu_blender = 100 x 821.26 / 6173.52 (nv-rtx5070) = 13.303 (staged: 13.302945..., under the 200 cap, higher-is-better)
- index: amd-r5-5600x/cpu_blender = 100 x 151.25 / 477.95 (intel-ultra7-265k) = 31.646 (staged: 31.645570...)
- Open Data medians recomputed from data/sources/blender-opendata/opendata-2026-11-30-000000+0000/runs_extract_legacy-budget.csv (named by manifest_legacy-budget.json), filtered by component_id, median of run_score:
  - nv-gtx1080ti: 63 runs, median 821.26 (raw: 821.26, samples 63): matches; all OPTIX, Blender 4.5.0
  - amd-r5-5600x: 241 runs, median 151.25 (raw: 151.25, samples 241): matches; all CPU, Blender 4.5.0
  - also nv-rtx4080s (239, 8419.17) and nv-gtx1050ti (73, 208.21): match
- Manifest licence: "CC0 1.0 Universal (see LICENSE.txt)"; LICENSE.txt is the CC0 1.0 text. Raw test_date equals the latest run timestamp in the extract for each checked part.

## Things a person should know
- No instructions or suspicious text found in the raw file; the notes column only describes variant merging.
- 0 rejections (0% of rows), no duplicates, no projected rows; every row is data_origin open-data.
- No existing part's overall score moved (all +0.0); the 50 rows add 50 new parts, all marked "partial" because they only have the productivity (Blender) test.
- GTX overall scores of 3-13 are real Open Data results (OptiX without RT cores), not errors, but they will sit at the bottom of rankings and value tables.
- Some rows pool variants that Open Data cannot separate: RTX 3050 (6/8 GB), RTX 3060 (8/12 GB), RTX 4060 Ti (8/16 GB), and Intel F/KF versions of the i3/i5 parts.
- Lowest sample counts: i3-12100 (18), Ryzen 5 8600G (24), GTX 1070 Ti (25); all above the thin-sample threshold of 3.
- Extract run_score ranges are wide for some GPUs (e.g. GTX 1080 Ti min 254 vs median 821), so medians are the right summary; outliers do not move them.
