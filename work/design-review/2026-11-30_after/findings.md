# Design review after three dashboard fixes (30 Nov 2026)

Checked by the dashboard-tester subagent with Chrome DevTools MCP at http://localhost:8501 (window 1036x582, plus 390px phone
width). Compared against the "before" screenshot in
`work/runs/20261130-140913_bench_blender-opendata-legacy-budget_2026-11-30/dashboard.png`.
Written to disk by the main session from the tester's report (subagents cannot write report files here).

Console: no errors or warnings. DevTools issue "No label associated with a form field" x23 (Streamlit widgets).

## 1. Headline cards: fixed, better
- Before: names cut off ("GeForce RT…") and the price line was truncated.
- After: full names, long ones wrap inside the card; score / launch price / release year line complete.
- Phone width (390px): cards stack, text readable, no sideways scrolling. (`headline_desktop.png`, `headline_phone.png`)
- Minor: at 1036x582 the cards start at the bottom of the first screen; their lower edge is just out of view.

## 2. "On Blender rendering only" row: fixed, better
- Default $700: overall row, then Blender row, then the "Why some parts are marked *" note. (`blender_row.png`)
- Release years 2016-2019: overall row disappears, Blender row stays (RTX 2060 SUPER best value, RTX 2080 SUPER fastest). (`blender_row_2016-2019.png`)
- Still confusing:
  - At default $700 the Blender row picks the same modern cards (RTX 5070, RTX 4070 SUPER); no older part reaches the headline.
  - At 2016-2019 the note says "left out of the overall picks above" but no overall row is shown and nothing says why.
  - Best-value card at 2016-2019 says "-54% rendering speed per dollar vs the GeForce RTX 5070": a negative number on a
    "best value" card reads as bad news, and the 5070 is not in that view.
  - Counts disagree: row says "15 older and budget parts", note says "16 of the 16 parts shown" (the extra one is over budget).

## 3. Ranking budget toggle: fixed, better
- On by default with caption "12 parts over your budget hidden…"; off shows 12 more, labelled "(over budget)". (`ranking_budget_on.png`, `ranking_budget.png`)
- Still confusing:
  - Over-budget bars look the same as the others; only the text label marks them.
  - Blender-only parts (all-orange bars, marked *) rank above complete-score parts, e.g. RTX 4070 SUPER * above RTX 5070.

## Other
- Header now names `data/raw/bench_2026-11-15.csv` with 218 results from 4 batches (the before screenshot showed 166 from 3):
  run 20261130-141242_bench_2026-11-15 was published in between. Data date 2026-11-29 matches the database.
