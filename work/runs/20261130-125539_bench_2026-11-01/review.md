# Review of 20261130-125539_bench_2026-11-01
VERDICT: PASS

## Verify script
8/8 checks passed; warnings: none. (Row accounting: raw 100 = accepted 99 + rejected 0 + duplicates 1; 99 rows traced; 116 results, all indices and 17 overall scores recalculated and matching; reference parts score 100.)

## Hand checks
- raw line 21 (GPU): raw "NVIDIA GeForce RTX 4090, gpu_4k_fps, 98.8 FPS, samples 6, 2026-10-06" vs clean "nv-rtx4090, gpu_4k_fps, 98.8, 6, 2026-10-06": matches (alias maps to nv-rtx4090 in components.csv).
- raw line 52 (CPU): raw "Intel Core Ultra 9 285K, Cinebench 2024 multi, "2,427" points, samples 3, 2026-10-13" vs clean "intel-ultra9-285k, cpu_cb2024_multi, 2427.0, 3, 2026-10-13": matches (test alias and thousands separator handled correctly).
- raw line 5 (largest value in 02_clean.csv): raw "geforce rtx 5090 , gpu_port_royal, 36727 points, samples 6, 2026-10-06" vs clean "nv-rtx5090, gpu_port_royal, 36727.0, 6, 2026-10-06": matches (case/whitespace normalised).
- duplicate: raw line 9 is identical to line 8 (RTX 5080 gpu_4k_fps 87.1); dropping it is correct.
- index: nv-rtx4090/gpu_4k_fps = 100 x 98.8 / 58.2 (nv-rtx5070 reference) = 169.76 (staged: 169.759, under the 200 cap, higher is better).
- Blender Open Data median recheck: not applicable, every row has data_origin = review-approx (no open-data rows, no manifest to check).

## Things a person should know
- This is the first run (database had 0 published runs), so every part is "new"; there is no before/after change to check for a >10 point swing.
- All 99 rows are "review-approx" demo approximations ("Public review roundup, Oct 2026 (demo approximation)"), not real measured open data.
- 0 rejections (0%); the only dropped row is an exact duplicate (line 9). No notes or instruction-like text found in the raw file.
- No projected rows; upcoming parts (RTX 5080 SUPER, Nova Lake, Zen 6) have no data in this run.
- 13 accepted rows from released parts sit at samples = 3, exactly the thin_samples threshold (e.g. RTX 5090 1440p, RTX 4090 Port Royal and Blender, RX 9060 XT 16GB 4K, 285K CB multi and GB6 multi, 7800X3D GB6 single/multi, M5 power, M5 Max GB6 single).
- 8 indices hit the 200 cap: RTX 5090 4K/TSE/Port Royal/Blender, RTX 4090 Blender (201.9), and cpu_efficiency for M5 (416.6), M5 Max (316.1), M4 Max (275.4). Uncapped values are stored.
- Apple M5, M5 Max and M4 Max are partial scores (no gaming test, as designed) and have no value index; Apple M5 Max also has no recorded price.
