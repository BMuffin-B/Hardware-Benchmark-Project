# Review of 20261130-124126_bench_2026-11-01
VERDICT: PASS

## Verify script
8/8 checks passed; warnings: none.
(row accounting 100 = 99 accepted + 0 rejected + 1 duplicate; 99 rows traced to raw; rules obeyed; 116 results, all indices, reference = 100, 17 overall scores all recalculated and matching; no rejected row accepted.)

## Hand checks
- raw line 2 (GPU): raw "NVIDIA GeForce RTX 5090, gpu_4k_fps, 128, 2026-10-23, 12 samples" -> clean nv-rtx5090 / gpu_4k_fps / 128.0 / 2026-10-23 / 12. Matches.
- raw line 70 (CPU): raw "Ryzen 9 9950X3D, cpu_cb2024_multi, \"2,275\", 10/9/2026, 6 samples" -> clean amd-r9-9950x3d / cpu_cb2024_multi / 2275.0 / 2026-10-09 / 6. Matches (thousands comma and US date normalised correctly).
- raw line 5 (largest value in 02_clean): raw "geforce rtx 5090 , gpu_port_royal, 36727, 2026-10-06, 6 samples" -> clean nv-rtx5090 / gpu_port_royal / 36727.0 / 2026-10-06. Matches (lower-case name with trailing space mapped correctly).
- index: amd-rx9070xt / gpu_4k_fps = 100 x 73.3 / 58.2 (nv-rtx5070) = 125.945 (staged: 125.94501718213058). Higher-is-better, under cap. Matches.
- index (capped): nv-rtx5090 / gpu_port_royal = 100 x 36727 / 14899 = 246.51 -> capped 200 (staged: uncapped 246.506, index 200). Matches.
- overall: nv-rtx5090 = 0.45 x 193.578 + 0.35 x 200 + 0.20 x 90.677 = 87.110 + 70.000 + 18.135 = 175.245 (staged: 175.245). Matches.
- overall (partial): apple-m5 = (0.35 x 103.353 + 0.20 x 200) / 0.55 = 138.50 (staged: 138.497). Matches.

## Things a person should know
- This is the first run: the database has 0 published runs, so every part is "new" and the "score moved more than 10 points" check does not apply.
- 0 rows rejected (0% of rows). One exact duplicate dropped: raw line 9 duplicates line 8 (RTX 5080 4K 87.1). This is correct.
- 13 accepted rows have only 3 samples, which equals the `thin_samples` setting of 3. The pipeline raised no thin-sample warnings, so it seems to treat 3 as acceptable. All of these are released parts. Examples: RTX 4090 Blender, which hits the 200 cap, RTX 5090 1440p, RX 9060 XT 4K, and Ultra 9 285K CB multi and GB6 multi. Every test has exactly 1 measurement.
- The 200 index cap is in effect for 8 indices: RTX 5090 (4K, Blender, Port Royal, TSE), RTX 4090 Blender, and CPU efficiency for all three Apple chips (uncapped 275, 417 and 316). The Apple chips are partial scores with no gaming test. Efficiency gets about 36% of their weight after re-scaling, so the capped 200 still lifts them to the top 3 CPU scores (159.4, 149.1, 138.5). Readers should not compare these directly with full scores.
- No projected values. Every row is `review-approx` ("demo approximation"), and no upcoming part appears in this file. These are approximated figures, not measured lab results.
- The Apple chips have no value index (Mac rule). M5 Max also has no recorded price.
- The raw file is messy but was handled correctly in the rows checked: mixed part names, test aliases ("Time Spy Extreme", "Blender Benchmark"), "1,234" numbers, MM/DD/YYYY dates and blank units.
- No instruction-like text was found in the raw file or the run outputs.
