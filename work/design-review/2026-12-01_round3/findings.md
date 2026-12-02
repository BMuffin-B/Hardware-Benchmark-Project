# Design review, round 3 (1 Dec 2026)

Checked by the main session with Chrome DevTools MCP at http://localhost:8501 (graphics card view, $700, all years),
plus a headless Streamlit AppTest over 7 views (default, budget toggle off, CPU, 2016-2019, Blender only, GTX 1080 Ti, Apple M5).
No exceptions; console has no errors or warnings. Follows `../2026-11-30_after-round2/findings.md`.

## Round-2 flaws: fixed
1. **Legend looked hatched** when the budget toggle was off: the legend now uses separate plain swatches, so hatching
   (over budget) only appears on the bars. (`ranking_complete.png`)
2. **Partial bars looked darker** on the dark theme: transparency replaced by a lighter tint of the same colour (55% white),
   so they read as pale on both themes. Hatching on them is now dark, so it stays visible. (`ranking_partial.png`)
3. **Partial bars competed on length:** they now have their own chart below the main ranking, with the heading
   "Parts with a partial score * : ranked separately, not comparable with the ranking above". Both charts use the same
   x scale, so the numbers stay honest. (`ranking_partial.png`)
   - Found while testing: the partial chart's legend overlapped its first bar; more top margin fixed it.

## New: where a part stands (rank and range)
Asked for by the user, modelled on how UserBenchmark shows a speed rank, a spread of user runs and per-task scores.
- **Headline cards** now say e.g. "Ranks 4th of 8 released graphics cards with a complete score · range: low 61, average 114, high 175".
- **Ranking table** has a "Rank of N" column.
- **New section "Where does a part stand against the competition?"** (`stand_rank_range.png`, `stand_tasks_runs.png`):
  - Speed rank ("4th of 8"), "faster than 4 of the other 7", and which third it falls in.
  - A strip of every released part with red / amber / green thirds, the average marked, and low / average / high named.
  - "By kind of task": gaming, work apps and efficiency, each with a bar, rank, average and high.
  - "How much real runs vary": a histogram of the part's individual Blender Open Data runs, with poor (10th percentile),
    typical (median, the value the score uses) and great (90th percentile) marked. Example: RTX 5070, 914 runs, 93 / 100 / 106.
  - A partial-score part (e.g. GTX 1080 Ti) is ranked on Blender, the test every part has: 33rd of 41.

## Still to watch
- In overall mode the field is small (8 GPUs, 6 CPUs with a complete score), because most parts only have Blender results.
- The work-apps tile mixes parts with one test (Blender) and parts with several; a caption says so.
- Empty cells in the table show "None" (Streamlit default).
