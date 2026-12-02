# Review of 20261130-141242_bench_2026-11-15
VERDICT: PASS

## Verify script
8/8 checks passed (row accounting 54 = 52 + 2 + 0; 52 rows traced; rules obeyed; 196 results, all indices and 70 overall scores recalculated and matching; reference parts at 100; no rejected row accepted).
Warnings (9): GTX 1050 Ti / 1060 6GB / 1070 / 1070 Ti / 1080 / 1080 Ti / 1650 / 1660 SUPER / 1660 Ti overall 3-13. These come from previously published open-data Blender results (GTX cards have no RT cores, so OptiX renders are far slower); none of them change in this run (+0.0 each). Expected, not an error.

## Hand checks
- raw line 44 (GPU): raw `RTX 5090, gpu_4k_fps, 130, fps, samples 8, 2026-11-06` vs clean `nv-rtx5090, gpu_4k_fps, 130.0, 8, 2026-11-06` - matches (alias "RTX 5090" is in the catalog for nv-rtx5090).
- raw line 10 (CPU): raw `i9-14900K, cpu_gb6_single, 3063, pts, samples 31, 2026-11-05` vs clean `intel-i9-14900k, cpu_gb6_single, 3063.0, 31, 2026-11-05` - matches.
- raw line 32 (largest value): raw `Nova Lake 52-core, cpu_gb6_multi, "30,000", points, samples 1, 2026-11-14, projected` vs clean `intel-novalake-flagship, cpu_gb6_multi, 30000.0, 1, 2026-11-14, projected` - matches (thousands separator parsed correctly; catalog status = upcoming, so projected is allowed).
- index: nv-rtx5080/gpu_4k_fps = 100 x 87.3917 / 58.3647 (reference nv-rtx5070) = 149.73 (staged: 149.73). Higher-is-better, below the 200 cap, so no inversion or capping applies. (Cross-check of cap: nv-rtx5090/gpu_4k_fps uncapped 220.68 -> staged 200.)
- Open-data median check: not applicable. Every row in this raw file is `review-approx` or `projected`; none is `open-data`. The open-data rows in 03_results.csv come from earlier published runs.

## Things a person should know
- Rejections: 2 of 54 rows (3.7%), both sensible. Line 19 "GeForce RTX 5060 Ti" is not in the spec catalog (needs a cited spec sheet before it can be scored). Line 41 Core Ultra 9 285K Cinebench 2024 multi = 24500 is outside 100-10000; real values are about 2,400, so this looks like an extra digit or a Cinebench R23 score from a "Forum post (demo)" source.
- Three new projected parts enter the ranking: GeForce RTX 5080 SUPER (144.5), Zen 6 Olympic Ridge flagship (139.3), Nova Lake-S 52-core (133.4). All are `upcoming` in the catalog and every one of their rows is `data_origin = projected` with 1 sample from a "Leak and rumour roundup". They must stay labelled as projections on the dashboard, not test results.
- No released part received a projected value. Released parts in this batch have 4-40 samples each (lowest: RX 9070 XT 4K, 4 samples).
- Largest overall-score move for an existing part is +0.7 (RX 7900 XTX, RX 9070); nothing near the 10-point threshold.
- All non-projected rows are demo approximations (`review-approx`), not measurements of ours.
- No instruction-like text found in the raw file or run outputs. Minor cosmetic point: several projected rows have a truncated settings string ("... no upscaling, driver ") and mixed date formats (11/14/2026), both normalised correctly by the pipeline.
